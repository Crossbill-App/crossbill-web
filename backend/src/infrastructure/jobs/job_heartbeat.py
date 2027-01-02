"""Signs of life from a running SAQ job."""

import asyncio
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import structlog
from saq import Job

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def beating(job: Job) -> AsyncGenerator[None]:
    """Touch the job several times within its heartbeat limit while the block runs.

    Raises:
        ValueError: If the job has no heartbeat limit.
    """
    if not job.heartbeat:
        raise ValueError(f"{job.key} has no heartbeat limit")
    beat = asyncio.create_task(_beat(job, job.heartbeat / 5))
    try:
        yield
    finally:
        beat.cancel()
        await asyncio.gather(beat, return_exceptions=True)


async def _beat(job: Job, every_seconds: float) -> None:
    while True:
        await asyncio.sleep(every_seconds)
        try:
            await job.update()
        except Exception:
            logger.warning("job_heartbeat_failed", job_key=job.key, exc_info=True)
