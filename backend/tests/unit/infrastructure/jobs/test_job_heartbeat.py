"""Tests for the signs of life a long job gives while it runs."""

import asyncio

from saq import Job

from src.infrastructure.jobs.job_heartbeat import beating


class TouchedJob(Job):
    """Fails its first update, and tells when it got a later one."""

    touches = 0

    def __post_init__(self) -> None:
        self.touched_again = asyncio.Event()

    async def update(self, **kwargs: object) -> None:
        self.touches += 1
        if self.touches == 1:
            raise RuntimeError("the queue is away")
        self.touched_again.set()


async def test_a_running_job_keeps_beating_after_a_failed_beat_and_stops_with_its_block() -> None:
    # SAQ counts whole seconds; a fraction keeps the test fast.
    job = TouchedJob("index_book_text", heartbeat=0.01)  # pyright: ignore[reportArgumentType]

    async with beating(job):
        await asyncio.wait_for(job.touched_again.wait(), timeout=5)
    touches = job.touches
    await asyncio.sleep(0.02)

    assert job.touches == touches
