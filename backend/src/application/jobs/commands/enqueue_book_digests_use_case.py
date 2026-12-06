"""Use case for enqueuing batch digest generation for a book."""

import structlog

from src.application.common.ownership import require_book
from src.application.jobs.protocols.job_batch_repository import JobBatchRepositoryProtocol
from src.application.jobs.protocols.job_queue_service import JobQueueServiceProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.reading.protocols.chapter_digest_repository import (
    ChapterDigestRepositoryProtocol,
)
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects.ids import BookId, ChapterId, UserId
from src.domain.jobs.entities.job_batch import JobBatch, JobBatchType
from src.domain.jobs.exceptions import NoChaptersToDigestError

logger = structlog.get_logger(__name__)


class EnqueueBookDigestsUseCase:
    def __init__(
        self,
        chapter_repo: ChapterRepositoryProtocol,
        book_repo: BookRepositoryProtocol,
        batch_repo: JobBatchRepositoryProtocol,
        queue_service: JobQueueServiceProtocol,
        digest_repo: ChapterDigestRepositoryProtocol,
    ) -> None:
        self._chapter_repo = chapter_repo
        self._book_repo = book_repo
        self._batch_repo = batch_repo
        self._queue_service = queue_service
        self._digest_repo = digest_repo

    async def execute(
        self,
        book_id: BookId,
        user_id: UserId,
        *,
        overwrite_existing: bool = False,
    ) -> JobBatch:
        await require_book(self._book_repo, book_id, user_id)

        chapters = await self._chapter_repo.find_all_by_book(book_id, user_id)

        already_generated: set[ChapterId] = set()
        if not overwrite_existing:
            existing = await self._digest_repo.find_all_by_book_id(book_id)
            already_generated = {digest.chapter_id for digest in existing}

        eligible = [ch for ch in chapters if ch.id not in already_generated]

        if not eligible:
            raise NoChaptersToDigestError(book_id.value)

        batch = JobBatch.create(
            user_id=user_id,
            batch_type=JobBatchType.CHAPTER_DIGEST,
            reference_id=str(book_id.value),
            total_jobs=len(eligible),
        )
        batch = await self._batch_repo.save(batch)

        for chapter in eligible:
            try:
                job_key = await self._queue_service.enqueue(
                    "generate_chapter_digest",
                    retries=3,
                    timeout_seconds=300,
                    batch_id=batch.id.value,
                    book_id=book_id.value,
                    chapter_id=chapter.id.value,
                    user_id=user_id.value,
                )
                batch.add_job_key(job_key)
            except Exception:
                logger.exception(
                    "failed_to_enqueue_job",
                    chapter_id=chapter.id.value,
                    batch_id=batch.id.value,
                )
                break

        if not batch.job_keys:
            batch.cancel()
            await self._batch_repo.save(batch)
            raise DomainError("Failed to enqueue any jobs for digest generation")

        batch.total_jobs = min(batch.total_jobs, len(batch.job_keys))

        await self._batch_repo.save(batch)

        logger.info(
            "book_digest_batch_enqueued",
            batch_id=batch.id.value,
            book_id=book_id.value,
            total_jobs=batch.total_jobs,
            overwrite_existing=overwrite_existing,
        )
        return batch
