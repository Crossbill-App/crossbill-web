"""AI Chat Session endpoints: chapter quizzes and open discussions."""

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, status

from src.application.learning.commands.discussion.send_discussion_message_use_case import (
    SendDiscussionMessageUseCase,
)
from src.application.learning.commands.discussion.start_discussion_session_use_case import (
    StartDiscussionSessionUseCase,
)
from src.application.learning.commands.quiz.send_quiz_message_use_case import (
    SendQuizMessageUseCase,
)
from src.application.learning.commands.quiz.start_quiz_session_use_case import (
    StartQuizSessionUseCase,
)
from src.core import container
from src.domain.identity.entities.user import User
from src.infrastructure.common.dependencies import require_ai_enabled
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.epub_unavailable import EPUB_UNAVAILABLE_RESPONSES
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas.ai_chat_session_schemas import (
    CreateAIChatSessionResponse,
    SendChatMessageRequest,
    SendChatMessageResponse,
)

logger = structlog.get_logger(__name__)

router = APIRouter(tags=["ai-chat-sessions"])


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
        inject_use_case(container.learning.start_quiz_session_use_case)
    ),
) -> CreateAIChatSessionResponse:
    """Start a new quiz session for a chapter.

    \f
    Raises:
        ChapterNotFoundError: If the user has no such chapter (answers 404)
        BookNotFoundError: If the user has no such book (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    ai_chat_session_id, first_question = await use_case.start(chapter_id, current_user.id.value)
    return CreateAIChatSessionResponse(
        ai_chat_session_id=ai_chat_session_id, message=first_question
    )


@router.post(
    "/quiz-sessions/{ai_chat_session_id}/messages",
    response_model=SendChatMessageResponse,
    status_code=status.HTTP_200_OK,
)
@require_ai_enabled
async def send_quiz_message(
    ai_chat_session_id: int,
    body: SendChatMessageRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: SendQuizMessageUseCase = Depends(
        inject_use_case(container.learning.send_quiz_message_use_case)
    ),
) -> SendChatMessageResponse:
    """Send a message to an existing quiz session."""
    ai_response = await use_case.send(ai_chat_session_id, body.message, current_user.id.value)
    return SendChatMessageResponse(message=ai_response)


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
        inject_use_case(container.learning.start_discussion_session_use_case)
    ),
) -> CreateAIChatSessionResponse:
    """Start a discussion session for a chapter.

    \f
    Raises:
        ChapterNotFoundError: If the user has no such chapter (answers 404)
        BookNotFoundError: If the user has no such book (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    ai_chat_session_id, first_question = await use_case.start(chapter_id, current_user.id.value)
    return CreateAIChatSessionResponse(
        ai_chat_session_id=ai_chat_session_id, message=first_question
    )


@router.post(
    "/discussion-sessions/{ai_chat_session_id}/messages",
    response_model=SendChatMessageResponse,
    status_code=status.HTTP_200_OK,
)
@require_ai_enabled
async def send_discussion_message(
    ai_chat_session_id: int,
    body: SendChatMessageRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: SendDiscussionMessageUseCase = Depends(
        inject_use_case(container.learning.send_discussion_message_use_case)
    ),
) -> SendChatMessageResponse:
    """Send a message to an existing discussion session."""
    ai_response = await use_case.send(ai_chat_session_id, body.message, current_user.id.value)
    return SendChatMessageResponse(message=ai_response)
