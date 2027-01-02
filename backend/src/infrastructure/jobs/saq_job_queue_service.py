"""SAQ-backed implementation of JobQueueServiceProtocol."""

import structlog
from saq import Job, Queue

logger = structlog.get_logger(__name__)

_HEARTBEAT_SECONDS = 300
# SAQ counts every restart of the app during the job as an attempt.
_LONG_RUNNING_RETRIES = 100
_RETRY_DELAY_SECONDS = 60


def _log_unique(job: Job | None, function_name: str, key: str) -> None:
    logger.info(
        "job_enqueued" if job is not None else "job_already_enqueued",
        function=function_name,
        job_key=key,
    )


class SaqJobQueueService:
    def __init__(self, queue: Queue) -> None:
        self._queue = queue

    async def enqueue(
        self,
        function_name: str,
        retries: int = 3,
        timeout_seconds: int = 300,
        **kwargs: object,
    ) -> str:
        job = await self._queue.enqueue(
            function_name,
            retries=retries,
            timeout=timeout_seconds,
            **kwargs,
        )
        if job is None:
            raise RuntimeError(f"Failed to enqueue job: {function_name}")
        logger.info("job_enqueued", function=function_name, job_key=job.key)
        return job.key

    async def enqueue_unique(
        self, function_name: str, key: str, timeout_seconds: int = 300
    ) -> None:
        job = await self._queue.enqueue(function_name, key=key, timeout=timeout_seconds)
        _log_unique(job, function_name, key)

    async def enqueue_long_running(self, function_name: str, key: str) -> None:
        job = await self._queue.enqueue(
            function_name,
            key=key,
            timeout=0,  # SAQ reads 0 as no limit.
            heartbeat=_HEARTBEAT_SECONDS,
            retries=_LONG_RUNNING_RETRIES,
            retry_delay=_RETRY_DELAY_SECONDS,
        )
        _log_unique(job, function_name, key)

    async def abort(self, job_key: str) -> None:
        job = await self._queue.job(job_key)
        if job:
            await job.abort("Cancelled by user")
            logger.info("job_aborted", job_key=job_key)
