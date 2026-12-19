"""The two routes to a model that turns instructions and a conversation into cards."""

import asyncio
import json
import tempfile
from collections.abc import Awaitable, Callable, Sequence

from pydantic import BaseModel
from pydantic_ai import Agent, ModelMessage

from src.infrastructure.ai.ai_agents import QuestionAnswer
from src.infrastructure.ai.ai_model import get_ai_model

# The cards the model answers each user message with, in one conversation.
GenerateCards = Callable[[Sequence[str]], Awaitable[list[list[QuestionAnswer]]]]


def backend_model(instructions: str) -> GenerateCards:
    """Cards from the model the backend is configured for, the way production asks for them."""
    agent = Agent(get_ai_model(), output_type=list[QuestionAnswer], instructions=instructions)

    async def generate(user_messages: Sequence[str]) -> list[list[QuestionAnswer]]:
        history: list[ModelMessage] = []
        answers: list[list[QuestionAnswer]] = []
        for user_message in user_messages:
            result = await agent.run(user_message, message_history=history)
            history = result.all_messages()
            answers.append(result.output)
        return answers

    return generate


class _CliOutput(BaseModel):
    cards: list[QuestionAnswer]


def claude_cli(model: str, instructions: str) -> GenerateCards:
    """Cards from ``claude -p``, which bills the Claude Code login instead of an API key.

    The instructions replace the CLI's system prompt, and tools, MCP servers,
    settings and skills are off, so the model sees the instructions, the
    conversation and the output schema. Two things still differ from the
    backend's request: how the structured output is asked for, and that the
    CLI lets the model think before it answers.
    """
    command = [
        "claude",
        "--print",
        "--model",
        model,
        "--system-prompt",
        instructions,
        "--tools",
        "",
        "--strict-mcp-config",
        "--setting-sources",
        "",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--input-format",
        "stream-json",
        "--output-format",
        "stream-json",
        "--verbose",
        "--json-schema",
        json.dumps(_CliOutput.model_json_schema()),
    ]

    async def generate(user_messages: Sequence[str]) -> list[list[QuestionAnswer]]:
        # An empty working directory keeps project instructions out of the request.
        with tempfile.TemporaryDirectory() as empty_dir:
            process = await asyncio.create_subprocess_exec(
                *command,
                cwd=empty_dir,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                # One event is one line, and an event can carry the whole chapter.
                limit=16 * 1024 * 1024,
            )
            assert process.stdin is not None
            assert process.stdout is not None
            assert process.stderr is not None
            answers: list[list[QuestionAnswer]] = []
            for user_message in user_messages:
                event = {"type": "user", "message": {"role": "user", "content": user_message}}
                process.stdin.write(json.dumps(event).encode() + b"\n")
                await process.stdin.drain()
                answers.append(await _next_result(process.stdout, process.stderr))
            process.stdin.close()
            await process.wait()
        return answers

    return generate


async def _next_result(
    stdout: asyncio.StreamReader, stderr: asyncio.StreamReader
) -> list[QuestionAnswer]:
    while line := await stdout.readline():
        event = json.loads(line)
        if event["type"] != "result":
            continue
        if event["is_error"]:
            raise RuntimeError(f"claude reported an error: {event['result']}")
        return _CliOutput.model_validate(event["structured_output"]).cards
    raise RuntimeError(f"claude exited without a result: {(await stderr.read()).decode()}")
