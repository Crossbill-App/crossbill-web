from collections.abc import Awaitable, Sequence
from datetime import UTC, datetime

import structlog
from pydantic_ai import (
    AgentRunError,
    AgentRunResult,
    ModelMessage,
    ModelMessagesTypeAdapter,
    UsageLimits,
)
from pydantic_ai.messages import ModelRequest, ModelResponse, TextPart, UserPromptPart
from pydantic_core import to_jsonable_python

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.ai.protocols.ai_usage_repository import AIUsageRepositoryProtocol
from src.application.learning.protocols.ai_chat_session_service import (
    AIChatSessionFlashcardSuggestion,
    AIChatSessionReply,
)
from src.application.learning.protocols.ai_flashcard_service import (
    AIChapterFlashcardSuggestions,
    AIFlashcardSuggestion,
)
from src.application.learning.protocols.chapter_generation_context import ChapterGenerationInput
from src.application.learning.protocols.chapter_material import ChapterMaterialProtocol
from src.application.library.queries.book_list import BookListQueryProtocol
from src.application.reading.protocols.ai_digest_service import (
    DigestQuestion,
    DigestResult,
)
from src.application.semantic.queries.book_text_search_use_case import BookTextSearchUseCase
from src.application.semantic.queries.own_content_search_use_case import OwnContentSearchUseCase
from src.application.semantic.queries.search_scope import SearchScopeResolver
from src.domain.ai.entities.ai_usage_record import AIUsageRecord
from src.domain.common.types import SerializedMessageHistory
from src.domain.common.value_objects.ids import ChapterId, HighlightId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSessionKind
from src.domain.reading.entities.chapter_digest import AnsweredDigestQuestion
from src.infrastructure.ai.ai_agents import (
    CHAPTER_IDEA_TASK,
    CHAPTER_TERM_TASK,
    MAX_MODEL_REQUESTS_PER_CHAT_MESSAGE,
    QUIZ_DEFAULT_QUESTION_COUNT,
    ChatAgent,
    ChatRunDeps,
    QuestionAnswer,
    SavableFlashcardSuggestion,
    get_chapter_flashcard_suggestion_agent,
    get_digest_agent,
    get_discussion_agent,
    get_flashcard_suggestion_agent,
    get_question_discussion_agent,
    get_quiz_continuation_agent,
    get_quiz_start_agent,
)
from src.infrastructure.ai.citations import (
    AIChatSessionSources,
    with_markers_defused,
    without_uncited_results,
)

logger = structlog.get_logger(__name__)

MAX_CHAPTER_CONTEXT_CHARS = 10000
MAX_CHAPTER_GENERATION_CHARS = 120000
#: The tasks ask for at most four, which the model does not always hold to.
MAX_CHAPTER_SUGGESTIONS_PER_KIND = 4

#: The one ``AIUsageContext.entity_type`` whose ``entity_id`` names a chapter.
CHAPTER_ENTITY_TYPE = "chapter"


def chapter_id_of(usage_context: AIUsageContext) -> int:
    if usage_context.entity_type != CHAPTER_ENTITY_TYPE:
        raise ValueError(
            f"needs a {CHAPTER_ENTITY_TYPE} usage context, got {usage_context.entity_type!r}"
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


def chapter_flashcard_requests(chapter_message: str, tasks: Sequence[str]) -> list[str]:
    """The user messages of a chapter's flashcard conversation, one per task."""
    first, *rest = tasks
    return [f"{chapter_message}\n\n{first}", *rest]


def _bulleted(heading: str, items: Sequence[str]) -> str:
    lines = "\n".join(f"- {item}" for item in items)
    return f"--- {heading} ---\n{lines}"


class AIService:
    def __init__(
        self,
        *,
        usage_repository: AIUsageRepositoryProtocol,
        chapter_material: ChapterMaterialProtocol,
        book_list_query: BookListQueryProtocol,
        search_scope_resolver: SearchScopeResolver,
        own_content_search_use_case: OwnContentSearchUseCase,
        book_text_search_use_case: BookTextSearchUseCase,
    ) -> None:
        self.usage_repository = usage_repository
        self.chapter_material = chapter_material
        self.book_list_query = book_list_query
        self.search_scope_resolver = search_scope_resolver
        self.own_content_search_use_case = own_content_search_use_case
        self.book_text_search_use_case = book_text_search_use_case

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

    async def _run[OutputT](
        self, run: Awaitable[AgentRunResult[OutputT]], usage_context: AIUsageContext
    ) -> AgentRunResult[OutputT]:
        """The result of an agent's run, once the tokens it used are recorded."""
        try:
            result = await run
        except AgentRunError as error:
            await self._save_failed_run_usage(error, usage_context)
            raise
        usage = result.usage
        await self._save_usage(
            usage_context, result.response.model_name, usage.input_tokens, usage.output_tokens
        )
        return result

    async def _save_failed_run_usage(
        self, error: AgentRunError, usage_context: AIUsageContext
    ) -> None:
        """Record what a run used before it failed, if the model answered it at all."""
        conversation = error.conversation
        if conversation is None or conversation.usage.requests == 0:
            return
        last_response = next(
            message
            for message in reversed(conversation.messages)
            if isinstance(message, ModelResponse)
        )
        await self._save_usage(
            usage_context,
            last_response.model_name,
            conversation.usage.input_tokens,
            conversation.usage.output_tokens,
        )

    async def generate_digest(self, content: str, usage_context: AIUsageContext) -> DigestResult:
        content = truncate_chapter_content(content, chapter_id=chapter_id_of(usage_context))
        result = await self._run(get_digest_agent().run(content), usage_context)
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
        result = await self._run(get_flashcard_suggestion_agent().run(content), usage_context)
        return _suggestions(result.output)

    async def generate_chapter_flashcard_suggestions(
        self, generation_input: ChapterGenerationInput, usage_context: AIUsageContext
    ) -> AIChapterFlashcardSuggestions:
        agent = get_chapter_flashcard_suggestion_agent()
        chapter = chapter_flashcard_prompt(
            generation_input, chapter_id=chapter_id_of(usage_context)
        )
        term_request, idea_request = chapter_flashcard_requests(
            chapter, (CHAPTER_TERM_TASK, CHAPTER_IDEA_TASK)
        )
        terms = await self._run(agent.run(term_request), usage_context)
        ideas = await self._run(
            agent.run(idea_request, message_history=terms.all_messages()), usage_context
        )
        return AIChapterFlashcardSuggestions(
            terms=_suggestions(terms.output[:MAX_CHAPTER_SUGGESTIONS_PER_KIND]),
            ideas=_suggestions(ideas.output[:MAX_CHAPTER_SUGGESTIONS_PER_KIND]),
        )

    async def _respond(
        self,
        agent: ChatAgent,
        prompt: str,
        *,
        chapter_id: ChapterId,
        user_id: UserId,
        usage_context: AIUsageContext,
        message_history: Sequence[ModelMessage] | None = None,
    ) -> AIChatSessionReply:
        deps = ChatRunDeps(
            chapter_id=chapter_id,
            user_id=user_id,
            chapter_material=self.chapter_material,
            books=self.book_list_query,
            search_scopes=self.search_scope_resolver,
            own_content=self.own_content_search_use_case,
            book_text=self.book_text_search_use_case,
            sources=AIChatSessionSources.from_history(message_history or ()),
        )
        result = await self._run(
            agent.run(
                prompt,
                message_history=message_history,
                deps=deps,
                usage_limits=UsageLimits(request_limit=MAX_MODEL_REQUESTS_PER_CHAT_MESSAGE),
            ),
            usage_context,
        )
        text = result.output or ""
        return AIChatSessionReply(
            text=text,
            sources=deps.sources.cited_in(text),
            flashcard_suggestions=[
                _ai_chat_session_suggestion(f) for f in deps.flashcard_suggestions
            ],
            note_suggestions=deps.note_suggestions,
            message_history=to_jsonable_python(without_uncited_results(result.all_messages())),
        )

    async def start_quiz(
        self,
        chapter_content: str,
        *,
        chapter_id: ChapterId,
        user_id: UserId,
        usage_context: AIUsageContext,
    ) -> tuple[str, SerializedMessageHistory]:
        agent = get_quiz_start_agent()
        chapter_content = truncate_chapter_content(chapter_content, chapter_id=chapter_id.value)
        prompt = f"The reader wants to be quizzed on this chapter. Ask {QUIZ_DEFAULT_QUESTION_COUNT} questions total.\n\n--- CHAPTER CONTENT ---\n{chapter_content}"
        reply = await self._respond(
            agent, prompt, chapter_id=chapter_id, user_id=user_id, usage_context=usage_context
        )
        return reply.text, reply.message_history

    def seed_discussion_context(
        self, chapter_content: str, assistant_opener: str, *, chapter_id: int
    ) -> SerializedMessageHistory:
        """A history that opens a discussion of the chapter, built without calling the model."""
        prompt = "\n\n".join(
            [
                "The reader wants to chat about the contents of this chapter.",
                _chapter_section(chapter_content, chapter_id=chapter_id),
            ]
        )
        return _seeded_history(prompt, assistant_opener)

    def seed_question_discussion_context(
        self,
        chapter_content: str,
        question: AnsweredDigestQuestion,
        assistant_opener: str,
        *,
        chapter_id: int,
    ) -> SerializedMessageHistory:
        """A history that opens a discussion of one answered question, built without the model."""
        prompt = "\n\n".join(
            [
                "The reader wants to discuss their answer to a comprehension question about"
                " this chapter.",
                _chapter_section(chapter_content, chapter_id=chapter_id),
                f"--- QUESTION ---\n{with_markers_defused(question.question)}",
                f"--- THE READER'S ANSWER ---\n{with_markers_defused(question.user_answer)}",
                "--- REFERENCE ANSWER, GENERATED TOGETHER WITH THE QUESTION ---\n"
                f"{with_markers_defused(question.answer)}",
            ]
        )
        return _seeded_history(prompt, assistant_opener)

    async def continue_ai_chat_session(
        self,
        kind: AIChatSessionKind,
        user_message: str,
        message_history: SerializedMessageHistory,
        *,
        chapter_id: ChapterId,
        user_id: UserId,
        usage_context: AIUsageContext,
    ) -> AIChatSessionReply:
        restored = ModelMessagesTypeAdapter.validate_python(message_history)
        return await self._respond(
            _ai_chat_session_agent(kind),
            user_message,
            chapter_id=chapter_id,
            user_id=user_id,
            usage_context=usage_context,
            message_history=restored,
        )


def _ai_chat_session_agent(kind: AIChatSessionKind) -> ChatAgent:
    match kind:
        case AIChatSessionKind.QUIZ:
            return get_quiz_continuation_agent()
        case AIChatSessionKind.DISCUSSION:
            return get_discussion_agent()
        case AIChatSessionKind.QUESTION_DISCUSSION:
            return get_question_discussion_agent()


def _chapter_section(chapter_content: str, *, chapter_id: int) -> str:
    truncated = truncate_chapter_content(chapter_content, chapter_id=chapter_id)
    return f"--- CHAPTER CONTENT ---\n{with_markers_defused(truncated)}"


def _seeded_history(prompt: str, assistant_opener: str) -> SerializedMessageHistory:
    """The prompt as the opening user message, answered by the fixed opener."""
    messages: list[ModelMessage] = [
        ModelRequest(parts=[UserPromptPart(content=prompt)]),
        ModelResponse(parts=[TextPart(content=assistant_opener)]),
    ]
    return to_jsonable_python(messages)


def _suggestions(flashcards: Sequence[QuestionAnswer]) -> list[AIFlashcardSuggestion]:
    return [AIFlashcardSuggestion(question=f.question, answer=f.answer) for f in flashcards]


def _ai_chat_session_suggestion(
    flashcard: SavableFlashcardSuggestion,
) -> AIChatSessionFlashcardSuggestion:
    return AIChatSessionFlashcardSuggestion(
        question=flashcard.question,
        answer=flashcard.answer,
        highlight_id=None
        if flashcard.highlight_id is None
        else HighlightId(flashcard.highlight_id),
    )
