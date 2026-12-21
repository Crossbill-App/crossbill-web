"""Use case for generating a chapter digest."""

from datetime import UTC, datetime

import structlog

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.reading.protocols.ai_digest_service import (
    AIDigestServiceProtocol,
)
from src.application.reading.protocols.chapter_digest_repository import (
    ChapterDigestRepositoryProtocol,
)
from src.application.reading.services.chapter_content_reader import ChapterContentReader
from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_enqueuer import EmbeddingEnqueuerProtocol
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.reading.entities.chapter_digest import (
    ChapterDigest,
)
from src.domain.reading.exceptions import ChapterTooShortToDigestError

logger = structlog.get_logger(__name__)


class GenerateChapterDigestUseCase:
    """Use case for generating a chapter digest."""

    def __init__(
        self,
        digest_repo: ChapterDigestRepositoryProtocol,
        chapter_content_reader: ChapterContentReader,
        ai_digest_service: AIDigestServiceProtocol,
        embedding_enqueuer: EmbeddingEnqueuerProtocol,
    ) -> None:
        self.digest_repo = digest_repo
        self.chapter_content_reader = chapter_content_reader
        self.ai_digest_service = ai_digest_service
        self._embedding_enqueuer = embedding_enqueuer

    async def generate_digest(self, chapter_id: ChapterId, user_id: UserId) -> ChapterDigest:
        """Generate a new digest for a chapter."""
        # 1. Extract chapter content
        chapter_content = (await self.chapter_content_reader.read(chapter_id, user_id)).text

        min_chapter_length = 50
        if not chapter_content or len(chapter_content.strip()) < min_chapter_length:
            raise ChapterTooShortToDigestError(chapter_id.value)

        # 5. Call AI service
        try:
            usage_context = AIUsageContext(
                user_id=user_id,
                task_type="digest",
                entity_type="chapter",
                entity_id=chapter_id.value,
            )
            ai_result = await self.ai_digest_service.generate_digest(chapter_content, usage_context)
        except Exception as e:
            logger.error("ai_service_failed", error=str(e))
            raise DomainError(f"Failed to generate digest: {e}") from e

        # 6. Create entity, or regenerate the chapter's existing digest from it
        entity = ChapterDigest.create(
            chapter_id=chapter_id,
            summary=ai_result.summary,
            keypoints=ai_result.keypoints,
            questions=ai_result.questions,
            generated_at=datetime.now(UTC),
            ai_model="ai-configured-model",
        )
        existing = await self.digest_repo.find_by_chapter_id(chapter_id)
        if existing:
            existing.regenerate(entity)
            entity = existing

        # 7. Save and return
        logger.info(
            "digest_generated",
            chapter_id=chapter_id.value,
            keypoints_count=len(ai_result.keypoints),
        )
        saved = await self.digest_repo.save(entity)

        await self._embedding_enqueuer.enqueue_for(
            ContentType.DIGEST, saved.id.value, user_id.value
        )

        return saved
