"""AI Chat Session endpoints: chapter quizzes, open discussions and question discussions."""

from dataclasses import asdict
from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, status
from pydantic import TypeAdapter

from src.application.learning.commands.discussion.start_discussion_session_use_case import (
    StartDiscussionSessionUseCase,
)
from src.application.learning.commands.question_discussion.start_question_discussion_use_case import (
    StartQuestionDiscussionUseCase,
)
from src.application.learning.commands.quiz.start_quiz_session_use_case import (
    StartQuizSessionUseCase,
)
from src.application.learning.commands.send_ai_chat_session_message_use_case import (
    SendAIChatSessionMessageUseCase,
)
from src.application.learning.protocols.ai_chat_session_sources import CitedSource
from src.domain.common.value_objects.ids import DigestQuestionId
from src.domain.identity.entities.user import User
from src.infrastructure.common.dependencies import require_ai_enabled
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.epub_unavailable import EPUB_UNAVAILABLE_RESPONSES
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas.ai_chat_session_schemas import (
    AIChatSessionFlashcardSuggestionItem,
    AIChatSessionNoteSuggestionItem,
    CitedSourceItem,
    CreateAIChatSessionResponse,
    CreateQuestionDiscussionResponse,
    SendChatMessageRequest,
    SendChatMessageResponse,
)

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["ai-chat-sessions"])

_cited_source_items: TypeAdapter[CitedSourceItem] = TypeAdapter(CitedSourceItem)


@router.post(
    "/chapters/{chapter_id}/quiz-sessions",
    response_model=CreateAIChatSessionResponse,
    status_code=status.HTTP_201_CREATED,
    responses=EPUB_UNAVAILABLE_RESPONSES,
)
@require_ai_enabled
async def create_quiz_session(
    chapter_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: StartQuizSessionUseCase = Depends(
        inject_use_case(lambda c: c.learning.start_quiz_session_use_case)
    ),
) -> CreateAIChatSessionResponse:
    """Start a new quiz session for a chapter.

    \f
    Raises:
        ChapterNotFoundError: If the user has no such chapter (answers 404)
        BookNotFoundError: If the user has no such book (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    ai_chat_session_id, first_message = await use_case.start(chapter_id, current_user.id.value)
    return CreateAIChatSessionResponse(ai_chat_session_id=ai_chat_session_id, message=first_message)


@router.post(
    "/chapters/{chapter_id}/discussion-sessions",
    response_model=CreateAIChatSessionResponse,
    status_code=status.HTTP_201_CREATED,
    responses=EPUB_UNAVAILABLE_RESPONSES,
)
@require_ai_enabled
async def create_discussion_session(
    chapter_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: StartDiscussionSessionUseCase = Depends(
        inject_use_case(lambda c: c.learning.start_discussion_session_use_case)
    ),
) -> CreateAIChatSessionResponse:
    """Start a discussion session for a chapter.

    \f
    Raises:
        ChapterNotFoundError: If the user has no such chapter (answers 404)
        BookNotFoundError: If the user has no such book (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    ai_chat_session_id, first_message = await use_case.start(chapter_id, current_user.id.value)
    return CreateAIChatSessionResponse(ai_chat_session_id=ai_chat_session_id, message=first_message)


@router.post(
    "/digest-questions/{question_id}/discussion-sessions",
    response_model=CreateQuestionDiscussionResponse,
    status_code=status.HTTP_201_CREATED,
    responses={
        **EPUB_UNAVAILABLE_RESPONSES,
        status.HTTP_409_CONFLICT: {"description": "The user has not answered the question."},
    },
)
@require_ai_enabled
async def create_question_discussion(
    question_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: StartQuestionDiscussionUseCase = Depends(
        inject_use_case(lambda c: c.learning.start_question_discussion_use_case)
    ),
) -> CreateQuestionDiscussionResponse:
    """Start a discussion of a Chapter Digest question the user has answered.

    The response carries the question and the user's answer the AI Chat
    Session was seeded with; the user writes its first message.

    \f
    Raises:
        DigestQuestionNotFoundError: If the user has no such question (answers 404)
        DigestQuestionUnansweredError: If the user's answer to it is blank (answers 409)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    started = await use_case.start(DigestQuestionId(question_id), current_user.id)
    return CreateQuestionDiscussionResponse(
        ai_chat_session_id=started.ai_chat_session_id.value,
        question=started.question.question,
        user_answer=started.question.user_answer,
    )


@router.post(
    "/ai-chat-sessions/{ai_chat_session_id}/messages",
    response_model=SendChatMessageResponse,
    status_code=status.HTTP_200_OK,
)
@require_ai_enabled
async def send_ai_chat_session_message(
    ai_chat_session_id: int,
    body: SendChatMessageRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: SendAIChatSessionMessageUseCase = Depends(
        inject_use_case(lambda c: c.learning.send_ai_chat_session_message_use_case)
    ),
) -> SendChatMessageResponse:
    """Send a message to an AI Chat Session of any kind and return the assistant's reply.

    A message that asks for flashcards also gets Flashcard Suggestions. They
    are not stored. One made from a highlight in the chapter names that
    highlight. A message that asks for notes gets Note Suggestions in the same
    way, each naming the highlights in the chapter it builds on.

    When the assistant searched the user's content or books, the reply marks what it
    took from a source with the source's id, and lists the sources it cites.

    \f
    Raises:
        AIChatSessionNotFoundError: If the user has no such AI Chat Session (answers 404)
    """
    reply = await use_case.send(ai_chat_session_id, body.message, current_user.id.value)
    return SendChatMessageResponse(
        message=reply.text,
        sources=[_cited_source_item(cited) for cited in reply.sources],
        flashcard_suggestions=[
            AIChatSessionFlashcardSuggestionItem(
                question=s.question,
                answer=s.answer,
                highlight_id=s.highlight_id.value if s.highlight_id else None,
            )
            for s in reply.flashcard_suggestions
        ],
        note_suggestions=[
            AIChatSessionNoteSuggestionItem(
                title=s.title,
                body=s.body,
                kind=s.kind,
                highlight_ids=[highlight_id.value for highlight_id in s.highlight_ids],
            )
            for s in reply.note_suggestions
        ],
    )


def _cited_source_item(cited: CitedSource) -> CitedSourceItem:
    return _cited_source_items.validate_python({"id": cited.id, **asdict(cited.source)})
