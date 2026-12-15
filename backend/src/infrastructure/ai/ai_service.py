from collections.abc import Sequence
from datetime import UTC, datetime

import structlog
from pydantic_ai import Agent, ModelMessage, ModelMessagesTypeAdapter
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_core import to_jsonable_python

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.ai.protocols.ai_usage_repository import AIUsageRepositoryProtocol
from src.application.learning.protocols.ai_flashcard_service import AIFlashcardSuggestion
from src.application.learning.protocols.chapter_generation_context import ChapterGenerationInput
from src.application.reading.protocols.ai_digest_service import (
    DigestQuestion,
    DigestResult,
)
from src.domain.ai.entities.ai_usage_record import AIUsageRecord
from src.domain.common.types import SerializedMessageHistory
from src.infrastructure.ai.ai_agents import (
    QuestionAnswer,
    get_chapter_flashcard_suggestion_agent,
    get_digest_agent,
    get_discussion_agent,
    get_flashcard_suggestion_agent,
    get_quiz_agent,
)

logger = structlog.get_logger(__name__)

MAX_CHAPTER_CONTEXT_CHARS = 10000
MAX_CHAPTER_GENERATION_CHARS = 120000

#: The one ``AIUsageContext.entity_type`` whose ``entity_id`` names a chapter.
CHAPTER_ENTITY_TYPE = "chapter"


def chapter_id_of(usage_context: AIUsageContext) -> int:
    if usage_context.entity_type != CHAPTER_ENTITY_TYPE:
        raise ValueError(
            f"chapter content truncation needs a {CHAPTER_ENTITY_TYPE} usage context, "
            f"got {usage_context.entity_type!r}"
        )
    return usage_context.entity_id


def truncate_chapter_content(
    content: str, *, chapter_id: int, limit: int = MAX_CHAPTER_CONTEXT_CHARS
) -> str:
    if len(content) <= limit:
        return content
    logger.info(
        "chapter_content_truncated",
        chapter_id=chapter_id,
        dropped_chars=len(content) - limit,
    )
    return content[:limit]


def chapter_flashcard_prompt(generation_input: ChapterGenerationInput, *, chapter_id: int) -> str:
    context = generation_input.context
    text = truncate_chapter_content(
        generation_input.text, chapter_id=chapter_id, limit=MAX_CHAPTER_GENERATION_CHARS
    )
    sections = [f"--- CHAPTER CONTENT ---\n{text}"]
    if context.highlights:
        sections.append(_bulleted("PASSAGES THE READER HIGHLIGHTED", context.highlights))
    if context.gist:
        sections.append(f"--- THE READER'S GIST OF THE CHAPTER ---\n{context.gist}")
    if context.digest_answers:
        answers = "\n\n".join(
            f"Q: {a.question}\nA: {a.user_answer}" for a in context.digest_answers
        )
        sections.append(f"--- THE READER'S ANSWERS TO COMPREHENSION QUESTIONS ---\n{answers}")
    if context.flashcard_questions:
        sections.append(
            _bulleted(
                "EXISTING FLASHCARD QUESTIONS: DO NOT REPEAT OR REPHRASE",
                context.flashcard_questions,
            )
        )
    return "\n\n".join(sections)


def _bulleted(heading: str, items: Sequence[str]) -> str:
    lines = "\n".join(f"- {item}" for item in items)
    return f"--- {heading} ---\n{lines}"


class AIService:
    def __init__(self, usage_repository: AIUsageRepositoryProtocol) -> None:
        self.usage_repository = usage_repository

    async def _save_usage(
        self,
        usage_context: AIUsageContext,
        model_name: str | None,
        input_tokens: int,
        output_tokens: int,
    ) -> None:
        record = AIUsageRecord.create(
            user_id=usage_context.user_id,
            task_type=usage_context.task_type,
            entity_type=usage_context.entity_type,
            entity_id=usage_context.entity_id,
            model_name=model_name or "unknown",
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            created_at=datetime.now(UTC),
        )
        await self.usage_repository.save(record)
        logger.info(
            "ai_usage_recorded",
            task_type=usage_context.task_type,
            entity_type=usage_context.entity_type,
            entity_id=usage_context.entity_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            model_name=model_name,
        )

    async def generate_digest(self, content: str, usage_context: AIUsageContext) -> DigestResult:
        agent = get_digest_agent()
        content = truncate_chapter_content(content, chapter_id=chapter_id_of(usage_context))
        result = await agent.run(content)
        usage = result.usage()
        await self._save_usage(
            usage_context, result.response.model_name, usage.input_tokens, usage.output_tokens
        )
        return DigestResult(
            summary=result.output.summary,
            keypoints=result.output.keypoints,
            questions=[
                DigestQuestion(q.question, q.answer) for q in result.output.questions_and_answers
            ],
        )

    async def generate_flashcard_suggestions(
        self, content: str, usage_context: AIUsageContext
    ) -> list[AIFlashcardSuggestion]:
        return await self._flashcards(get_flashcard_suggestion_agent(), content, usage_context)

    async def generate_chapter_flashcard_suggestions(
        self, generation_input: ChapterGenerationInput, usage_context: AIUsageContext
    ) -> list[AIFlashcardSuggestion]:
        prompt = chapter_flashcard_prompt(generation_input, chapter_id=chapter_id_of(usage_context))
        return await self._flashcards(
            get_chapter_flashcard_suggestion_agent(), prompt, usage_context
        )

    async def _flashcards(
        self,
        agent: Agent[None, list[QuestionAnswer]],
        prompt: str,
        usage_context: AIUsageContext,
    ) -> list[AIFlashcardSuggestion]:
        result = await agent.run(prompt)
        usage = result.usage()
        await self._save_usage(
            usage_context, result.response.model_name, usage.input_tokens, usage.output_tokens
        )
        return [AIFlashcardSuggestion(question=s.question, answer=s.answer) for s in result.output]

    async def _respond(
        self,
        agent: Agent[None, str],
        usage_context: AIUsageContext,
        prompt: str,
        message_history: Sequence[ModelMessage] | None = None,
    ) -> tuple[str, SerializedMessageHistory]:
        result = await agent.run(user_prompt=prompt, message_history=message_history)
        usage = result.usage()
        await self._save_usage(
            usage_context, result.response.model_name, usage.input_tokens, usage.output_tokens
        )
        serialized: SerializedMessageHistory = to_jsonable_python(result.all_messages())
        return result.output, serialized

    async def start_quiz(
        self, chapter_content: str, question_count: int, usage_context: AIUsageContext
    ) -> tuple[str, SerializedMessageHistory]:
        agent = get_quiz_agent()
        chapter_content = truncate_chapter_content(
            chapter_content, chapter_id=chapter_id_of(usage_context)
        )
        prompt = f"The reader wants to be quizzed on this chapter. Ask {question_count} questions total.\n\n--- CHAPTER CONTENT ---\n{chapter_content}"
        return await self._respond(agent, usage_context, prompt=prompt)

    async def continue_quiz(
        self,
        user_message: str,
        message_history: SerializedMessageHistory,
        usage_context: AIUsageContext,
    ) -> tuple[str, SerializedMessageHistory]:
        agent = get_quiz_agent()
        restored = ModelMessagesTypeAdapter.validate_python(message_history)
        return await self._respond(
            agent, usage_context, prompt=user_message, message_history=restored
        )

    def seed_discussion_context(
        self, chapter_content: str, assistant_opener: str, *, chapter_id: int
    ) -> SerializedMessageHistory:
        """Build an initial message history seeded with the chapter content, without
        calling the model. The content is stored as the opening user message (paired
        with the fixed opener as the assistant message) so that later continue_discussion
        calls have the chapter in context."""
        chapter_content = truncate_chapter_content(chapter_content, chapter_id=chapter_id)
        prompt = f"The reader wants to chat about the contents of this chapter.\n\n--- CHAPTER CONTENT ---\n{chapter_content}"
        messages: list[ModelMessage] = [
            ModelRequest(parts=[UserPromptPart(content=prompt)]),
            ModelResponse(parts=[TextPart(content=assistant_opener)]),
        ]
        return to_jsonable_python(messages)

    async def continue_discussion(
        self,
        user_message: str,
        message_history: SerializedMessageHistory,
        usage_context: AIUsageContext,
    ) -> tuple[str, SerializedMessageHistory]:
        agent = get_discussion_agent()
        restored = ModelMessagesTypeAdapter.validate_python(message_history)
        return await self._respond(
            agent, usage_context, prompt=user_message, message_history=restored
        )
