from datetime import UTC, datetime

import structlog

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.learning.protocols.ai_quiz_service import AIQuizServiceProtocol
from src.application.reading.services.chapter_content_reader import ChapterContentReader
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession, AIChatSessionKind

logger = structlog.get_logger(__name__)

QUIZ_DEFAULT_QUESTION_COUNT = 5


class StartQuizSessionUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        chapter_content_reader: ChapterContentReader,
        ai_quiz_service: AIQuizServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.chapter_content_reader = chapter_content_reader
        self.ai_quiz_service = ai_quiz_service

    async def start(self, chapter_id: int, user_id: int) -> tuple[int, str]:
        """Start a new quiz session for a chapter.

        Returns:
            Tuple of (ai_chat_session_id, first_message)
        """
        chapter_id_vo = ChapterId(chapter_id)
        user_id_vo = UserId(user_id)

        # 1. Extract chapter content
        content = (await self.chapter_content_reader.read(chapter_id_vo, user_id_vo)).text

        # 3. Create AI Chat Session
        ai_chat_session = AIChatSession.create(
            user_id=user_id_vo,
            chapter_id=chapter_id_vo,
            kind=AIChatSessionKind.QUIZ,
            created_at=datetime.now(UTC),
        )

        # 4. Run AI to get first question
        usage_context = AIUsageContext(
            user_id=user_id_vo,
            task_type="quiz",
            entity_type="chapter",
            entity_id=chapter_id,
        )
        first_message, message_history = await self.ai_quiz_service.start_quiz(
            content,
            QUIZ_DEFAULT_QUESTION_COUNT,
            chapter_id=chapter_id_vo,
            user_id=user_id_vo,
            usage_context=usage_context,
        )

        # 5. Persist the AI Chat Session with its message history
        ai_chat_session.message_history = message_history
        saved = await self.ai_chat_session_repo.create(ai_chat_session)

        logger.info(
            "quiz_session_started",
            ai_chat_session_id=saved.id.value,
            chapter_id=chapter_id,
        )

        return saved.id.value, first_message
