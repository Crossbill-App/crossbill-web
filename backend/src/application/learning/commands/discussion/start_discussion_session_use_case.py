from datetime import UTC, datetime

import structlog

from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.learning.protocols.ai_discussion_service import AIDiscussionServiceProtocol
from src.application.reading.services.chapter_content_reader import ChapterContentReader
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession, AIChatSessionKind

logger = structlog.get_logger(__name__)

DISCUSSION_OPENER = "What do you want to discuss about this chapter?"


class StartDiscussionSessionUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        chapter_content_reader: ChapterContentReader,
        ai_discussion_service: AIDiscussionServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.chapter_content_reader = chapter_content_reader
        self.ai_discussion_service = ai_discussion_service

    async def start(self, chapter_id: int, user_id: int) -> tuple[int, str]:
        """Start a new discussion session for a chapter.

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
            kind=AIChatSessionKind.DISCUSSION,
            created_at=datetime.now(UTC),
        )

        # 4. Seed the message history with the chapter content (no AI round-trip);
        #    the assistant reads it when the reader sends their first message.
        ai_chat_session.message_history = self.ai_discussion_service.seed_discussion_context(
            content, DISCUSSION_OPENER, chapter_id=chapter_id
        )
        saved = await self.ai_chat_session_repo.create(ai_chat_session)

        logger.info(
            "discussion_session_started",
            ai_chat_session_id=saved.id.value,
            chapter_id=chapter_id,
        )

        return saved.id.value, DISCUSSION_OPENER
