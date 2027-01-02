"""Enqueues the one job that indexes the text of Books."""

import structlog

from src.application.jobs.protocols.job_queue_service import JobQueueServiceProtocol
from src.config import Settings

logger = structlog.get_logger(__name__)

_JOB = "index_book_text"


class TextIndexEnqueuer:
    def __init__(self, queue_service: JobQueueServiceProtocol, settings: Settings) -> None:
        self._queue_service = queue_service
        self._settings = settings

    async def enqueue(self) -> None:
        if not self._settings.BOOK_TEXT_INDEX_ENABLED:
            return
        try:
            await self._queue_service.enqueue_long_running(_JOB, key=_JOB)
        except Exception:
            logger.exception("failed_to_enqueue_book_text_indexing")
