"""Protocol for job queue service wrapping SAQ."""

from typing import Protocol


class JobQueueServiceProtocol(Protocol):
    async def enqueue(
        self,
        function_name: str,
        retries: int = 3,
        timeout_seconds: int = 300,
        **kwargs: object,
    ) -> str:
        """Enqueue a job. Returns the SAQ job key."""
        ...

    async def enqueue_unique(
        self, function_name: str, key: str, timeout_seconds: int = 300
    ) -> None:
        """Enqueue a job under ``key``, unless one with that key is already queued or running."""
        ...

    async def abort(self, job_key: str) -> None:
        """Abort a job by key."""
        ...
