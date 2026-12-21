from dataclasses import dataclass
from datetime import UTC, datetime

import structlog

from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.learning.protocols.ai_question_discussion_service import (
    AIQuestionDiscussionServiceProtocol,
)
from src.application.reading.protocols.chapter_digest_repository import (
    ChapterDigestRepositoryProtocol,
)
from src.application.reading.services.chapter_content_reader import ChapterContentReader
from src.domain.common.value_objects.ids import AIChatSessionId, DigestQuestionId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession, AIChatSessionKind
from src.domain.reading.entities.chapter_digest import AnsweredDigestQuestion
from src.domain.reading.exceptions import DigestQuestionNotFoundError

logger = structlog.get_logger(__name__)

QUESTION_DISCUSSION_OPENER = "What would you like to discuss about this question?"


@dataclass(frozen=True)
class StartedQuestionDiscussion:
    ai_chat_session_id: AIChatSessionId
    opener: str
    question: AnsweredDigestQuestion


class StartQuestionDiscussionUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        chapter_digest_repository: ChapterDigestRepositoryProtocol,
        chapter_content_reader: ChapterContentReader,
        ai_question_discussion_service: AIQuestionDiscussionServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.chapter_digest_repo = chapter_digest_repository
        self.chapter_content_reader = chapter_content_reader
        self.ai_question_discussion_service = ai_question_discussion_service

    async def start(
        self, question_id: DigestQuestionId, user_id: UserId
    ) -> StartedQuestionDiscussion:
        """Start a discussion of a digest question the user answered, seeded without a model call."""
        digest = await self.chapter_digest_repo.find_by_question_id(question_id, user_id)
        if digest is None:
            raise DigestQuestionNotFoundError(question_id.value)
        question = digest.question(question_id).answered()
        content = (await self.chapter_content_reader.read(digest.chapter_id, user_id)).text

        ai_chat_session = AIChatSession.create(
            user_id=user_id,
            chapter_id=digest.chapter_id,
            kind=AIChatSessionKind.QUESTION_DISCUSSION,
            created_at=datetime.now(UTC),
        )
        ai_chat_session.message_history = (
            self.ai_question_discussion_service.seed_question_discussion_context(
                content,
                question,
                QUESTION_DISCUSSION_OPENER,
                chapter_id=digest.chapter_id.value,
            )
        )
        saved = await self.ai_chat_session_repo.create(ai_chat_session)

        logger.info(
            "question_discussion_started",
            ai_chat_session_id=saved.id.value,
            chapter_id=digest.chapter_id.value,
        )

        return StartedQuestionDiscussion(
            ai_chat_session_id=saved.id, opener=QUESTION_DISCUSSION_OPENER, question=question
        )
