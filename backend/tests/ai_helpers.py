"""Stand-ins for the pydantic-ai agents ``AIService`` runs."""

from collections.abc import Sequence
from types import SimpleNamespace
from typing import Any

from httpx import AsyncClient, Response
from pydantic_ai import ModelMessage, RequestUsage, UsageLimits
from pydantic_ai.messages import (
    ModelRequest,
    ModelResponse,
    ModelResponsePart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel
from pydantic_ai.profiles import ModelProfile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.learning.entities.ai_chat_session import AIChatSessionKind
from src.models import AIChatSession as AIChatSessionModel
from src.models import Chapter

FAKE_MODEL_NAME = "fake-model"
SCRIPTED_INPUT_TOKENS = 10
SCRIPTED_OUTPUT_TOKENS = 2


class FakeRunResult:
    """The parts of pydantic-ai's ``AgentRunResult`` that ``AIService`` reads."""

    def __init__(self, prompt: str, output: Any, history: list[ModelMessage]) -> None:  # noqa: ANN401
        self.output = output
        self.response = SimpleNamespace(model_name=FAKE_MODEL_NAME)
        self._messages = [
            *history,
            ModelRequest(parts=[UserPromptPart(content=prompt)]),
            ModelResponse(parts=[TextPart(content=str(output))]),
        ]

    @property
    def usage(self) -> SimpleNamespace:
        return SimpleNamespace(input_tokens=1, output_tokens=1)

    def all_messages(self) -> list[ModelMessage]:
        return self._messages


class FakeAgent:
    """Records the prompts and message histories it was run with.

    Run n answers with ``outputs[n]``, and the last output keeps answering once
    they run out. An exception as an output is raised instead.
    """

    def __init__(self, output: Any, *later_outputs: Any) -> None:  # noqa: ANN401
        self.outputs: list[Any] = [output, *later_outputs]
        self.received_prompts: list[str] = []
        self.received_histories: list[list[ModelMessage]] = []

    async def run(
        self,
        prompt: str,
        *,
        message_history: Sequence[ModelMessage] | None = None,
        deps: object = None,
        usage_limits: UsageLimits | None = None,
    ) -> FakeRunResult:
        history = list(message_history or [])
        output = self.outputs[min(len(self.received_prompts), len(self.outputs) - 1)]
        self.received_prompts.append(prompt)
        self.received_histories.append(history)
        if isinstance(output, BaseException):
            raise output
        return FakeRunResult(prompt, output, history)


class ScriptedModel:
    """The provider behind the real agents: answers each model request from a script.

    Request n is answered with ``responses[n]``, and the last response keeps
    answering once they run out. An exception as a response is raised instead.
    """

    def __init__(self) -> None:
        self.responses: list[ModelResponse | Exception] = []
        self.received_conversations: list[list[ModelMessage]] = []
        self.received_agent_infos: list[AgentInfo] = []
        self.model = FunctionModel(
            self._answer,
            model_name=FAKE_MODEL_NAME,
            profile=ModelProfile(
                supports_json_schema_output=True,
                supports_json_object_output=True,
                supports_cache=True,
                supported_cache_retentions=("5m", "1h"),
            ),
        )

    async def _answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        response = self.responses[min(len(self.received_conversations), len(self.responses) - 1)]
        self.received_conversations.append(list(messages))
        self.received_agent_infos.append(info)
        if isinstance(response, Exception):
            raise response
        return response


def text_response(text: str) -> ModelResponse:
    return _scripted_response(TextPart(content=text))


def tool_call_response(tool_name: str, **arguments: object) -> ModelResponse:
    return _scripted_response(ToolCallPart(tool_name=tool_name, args=arguments))


def in_one_response(*responses: ModelResponse) -> ModelResponse:
    """The parts of several responses as one, such as tool calls the model makes at once."""
    return _scripted_response(*(part for response in responses for part in response.parts))


def _scripted_response(*parts: ModelResponsePart) -> ModelResponse:
    usage = RequestUsage(input_tokens=SCRIPTED_INPUT_TOKENS, output_tokens=SCRIPTED_OUTPUT_TOKENS)
    return ModelResponse(parts=parts, usage=usage)


def tool_returns(message: ModelMessage) -> list[ToolReturnPart]:
    """What the tools answered in one message to the model."""
    return [part for part in message.parts if isinstance(part, ToolReturnPart)]


def user_prompts(messages: Sequence[ModelMessage]) -> list[str]:
    """The user prompts of a conversation, in order."""
    return [
        part.content
        for message in messages
        if isinstance(message, ModelRequest)
        for part in message.parts
        if isinstance(part, UserPromptPart) and isinstance(part.content, str)
    ]


def digest_output(
    summary: str = "A summary.",
    keypoints: list[str] | None = None,
    questions: list[tuple[str, str]] | None = None,
) -> SimpleNamespace:
    """The shape ``generate_digest`` unpacks out of its agent's output."""
    return SimpleNamespace(
        summary=summary,
        keypoints=keypoints if keypoints is not None else ["A key point."],
        questions_and_answers=[
            SimpleNamespace(question=question, answer=answer)
            for question, answer in (questions if questions is not None else [("Q?", "A.")])
        ],
    )


def flashcard_output(flashcards: list[tuple[str, str]]) -> list[SimpleNamespace]:
    """The shape ``generate_flashcard_suggestions`` unpacks out of its agent's output."""
    return [SimpleNamespace(question=question, answer=answer) for question, answer in flashcards]


async def _stored(db_session: AsyncSession, ai_chat_session_id: int) -> AIChatSessionModel:
    return (
        await db_session.execute(
            select(AIChatSessionModel).where(AIChatSessionModel.id == ai_chat_session_id)
        )
    ).scalar_one()


async def seeded_history(db_session: AsyncSession, ai_chat_session_id: int) -> str:
    """The message history the endpoint stored, as one searchable string."""
    return str((await _stored(db_session, ai_chat_session_id)).message_history)


async def stored_kind(db_session: AsyncSession, ai_chat_session_id: int) -> str:
    """The kind the endpoint stored, as the database holds it."""
    return (await _stored(db_session, ai_chat_session_id)).session_type


async def stored_ai_chat_session(
    db_session: AsyncSession, chapter: Chapter, kind: AIChatSessionKind, user_id: int
) -> AIChatSessionModel:
    ai_chat_session = AIChatSessionModel(
        user_id=user_id, chapter_id=chapter.id, session_type=kind.value, message_history=[]
    )
    db_session.add(ai_chat_session)
    await db_session.commit()
    await db_session.refresh(ai_chat_session)
    return ai_chat_session


async def send(client: AsyncClient, ai_chat_session_id: int, message: str) -> Response:
    return await client.post(
        f"/api/v1/ai-chat-sessions/{ai_chat_session_id}/messages", json={"message": message}
    )


def search(**arguments: object) -> ModelResponse:
    return tool_call_response("search_own_content", **{"query": "gates", **arguments})


def search_book_text(**arguments: object) -> ModelResponse:
    return tool_call_response("search_book_text", **{"query": "gates", **arguments})


async def reply_to(
    client: AsyncClient,
    ai_chat_session_id: int,
    scripted_model: ScriptedModel,
    *responses: ModelResponse,
) -> dict[str, Any]:
    """What the endpoint answers when one message gets these responses from the model."""
    scripted_model.received_conversations.clear()
    scripted_model.received_agent_infos.clear()
    scripted_model.responses = list(responses)
    response = await send(client, ai_chat_session_id, "What did I write about gates?")
    assert response.status_code == 200, response.text
    return response.json()


async def answers(
    client: AsyncClient,
    discussion_id: int,
    scripted_model: ScriptedModel,
    *calls: ModelResponse,
) -> list[ToolReturnPart]:
    """What the tools answer when one message makes the model do these calls in turn."""
    reply = await reply_to(client, discussion_id, scripted_model, *calls, text_response("Done."))
    assert reply["message"] == "Done."
    requests = scripted_model.received_conversations[-1][-2 * len(calls) :]
    return [answer for message in requests for answer in tool_returns(message)]
