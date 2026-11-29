from datetime import UTC, datetime

import structlog

from src.application.learning.protocols.ai_chat_service import AIChatServiceProtocol
from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.reading.services.chapter_text_reader import ChapterTextReader
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession
from src.domain.reading.exceptions import ChapterNotFoundError

logger = structlog.get_logger(__name__)

CHAT_OPENER = "What do you want to chat about this chapter?"


class StartChatSessionUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        chapter_repo: ChapterRepositoryProtocol,
        chapter_text_reader: ChapterTextReader,
        ai_chat_service: AIChatServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.chapter_repo = chapter_repo
        self.chapter_text_reader = chapter_text_reader
        self.ai_chat_service = ai_chat_service

    async def start(self, chapter_id: int, user_id: int) -> tuple[int, str]:
        """Start a new chat session for a chapter.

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
            session_type="chat",
            created_at=datetime.now(UTC),
        )

        # 4. Seed the message history with the chapter content (no AI round-trip);
        #    the model reads it when the reader sends their first message.
        session.message_history = self.ai_chat_service.seed_chat_context(
            content, CHAT_OPENER, chapter_id=chapter_id
        )
        saved_session = await self.ai_chat_session_repo.create(session)

        logger.info(
            "chat_session_started",
            session_id=saved_session.id.value,
            chapter_id=chapter_id,
        )

        return saved_session.id.value, CHAT_OPENER
