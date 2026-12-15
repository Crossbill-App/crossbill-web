"""SAQ job handler for content embedding generation."""

import structlog
from saq.types import Context

from src.application.semantic.commands.generate_content_embeddings_use_case import (
    GenerateContentEmbeddingsUseCase,
)
from src.application.semantic.content_type import ContentType
from src.infrastructure.jobs.handlers.job_context import saq_job_context

logger = structlog.get_logger(__name__)


class EmbeddingJobHandler:
    def __init__(
        self,
        generate_embeddings_use_case: GenerateContentEmbeddingsUseCase,
    ) -> None:
        self._generate_use_case = generate_embeddings_use_case

    async def generate(
        self,
        ctx: Context,
        *,
        content_type: ContentType,
        content_ids: list[int],
        batch_id: int | None = None,
    ) -> None:
        log = logger.bind(
            batch_id=batch_id,
            content_type=content_type.value,
            content_ids=content_ids,
            slice_size=len(content_ids),
            **saq_job_context(ctx),
        )
        log.info("embedding_job_started")
        try:
            await self._generate_use_case.execute(
                content_type=content_type, content_ids=content_ids
            )
        except Exception:
            # A slice fails as a unit, so its ids are the only record of which
            # content to look at -- and one of them is the reason. Logged here,
            # with the traceback, because otherwise the ids live only in the SAQ
            # job record; then re-raised, so the job still retries and the batch
            # still counts the failure.
            log.exception("embedding_job_failed")
            raise
        log.info("embedding_job_completed")
