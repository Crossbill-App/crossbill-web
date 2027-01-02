"""Tests for how jobs are put on the SAQ queue."""

from typing import Any, cast

from saq import Job, Queue

from src.infrastructure.jobs.saq_job_queue_service import SaqJobQueueService


class RecordingQueue:
    """Keeps the job SAQ would have stored."""

    def __init__(self) -> None:
        self.jobs: list[Job] = []

    async def enqueue(self, function_name: str, **fields: Any) -> Job:  # noqa: ANN401
        job = Job(function_name, **fields)
        self.jobs.append(job)
        return job


async def test_a_long_running_job_is_given_up_only_when_it_shows_no_sign_of_life() -> None:
    queue = RecordingQueue()

    await SaqJobQueueService(cast(Queue, queue)).enqueue_long_running("index_book_text", key="k")

    [job] = queue.jobs
    assert job.key == "k"
    assert job.timeout == 0
    assert job.heartbeat > 0
