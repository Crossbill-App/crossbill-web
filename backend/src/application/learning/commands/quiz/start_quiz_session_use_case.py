from datetime import UTC, datetime

import structlog

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.learning.protocols.ai_quiz_service import AIQuizServiceProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.reading.services.chapter_text_reader import ChapterTextReader
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession
from src.domain.reading.exceptions import ChapterNotFoundError

logger = structlog.get_logger(__name__)

QUIZ_DEFAULT_QUESTION_COUNT = 5


class StartQuizSessionUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        chapter_repo: ChapterRepositoryProtocol,
        chapter_text_reader: ChapterTextReader,
        ai_quiz_service: AIQuizServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.chapter_repo = chapter_repo
        self.chapter_text_reader = chapter_text_reader
        self.ai_quiz_service = ai_quiz_service

    async def start(self, chapter_id: int, user_id: int) -> tuple[int, str]:
        """Start a new quiz session for a chapter.

        Returns:
            Tuple of (session_id, first_question)
        """
        chapter_id_vo = ChapterId(chapter_id)
        user_id_vo = UserId(user_id)

        # 1. Verify chapter exists and user owns it
        chapter = await self.chapter_repo.find_by_id(chapter_id_vo, user_id_vo)
        if not chapter:
            raise ChapterNotFoundError(chapter_id)

        # 2. Extract chapter content
        content = await self.chapter_text_reader.read(chapter, user_id_vo)

        # 3. Create AI chat session
        session = AIChatSession.create(
            user_id=user_id_vo,
            chapter_id=chapter_id_vo,
            session_type="quiz",
            created_at=datetime.now(UTC),
        )

        # 4. Run AI to get first question
        usage_context = AIUsageContext(
            user_id=user_id_vo,
            task_type="quiz",
            entity_type="chapter",
            entity_id=chapter_id,
        )
        first_question, message_history = await self.ai_quiz_service.start_quiz(
            content, QUIZ_DEFAULT_QUESTION_COUNT, usage_context
        )

        # 5. Persist session with message history
        session.message_history = message_history
        saved_session = await self.ai_chat_session_repo.create(session)

        logger.info(
            "quiz_session_started",
            session_id=saved_session.id.value,
            chapter_id=chapter_id,
        )

        return saved_session.id.value, first_question
