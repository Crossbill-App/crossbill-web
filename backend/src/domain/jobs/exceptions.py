"""Jobs domain exceptions."""

from typing import TYPE_CHECKING

from src.domain.common.exceptions import (
    BusinessRuleViolationError,
    ConflictError,
    EntityNotFoundError,
)

if TYPE_CHECKING:
    from src.domain.jobs.entities.job_batch import JobBatchStatus, JobBatchType


class JobBatchNotFoundError(EntityNotFoundError):
    """Raised when a job batch cannot be found."""

    def __init__(self, batch_id: int) -> None:
        super().__init__("JobBatch", batch_id)


class ActiveJobBatchExistsError(ConflictError):
    """Raised when a batch type limited to one active run already has one."""

    def __init__(self, batch_type: "JobBatchType") -> None:
        super().__init__(
            f"An active {batch_type.value} batch already exists",
            {"batch_type": batch_type.value},
        )
        self.batch_type = batch_type


class NoChaptersToDigestError(BusinessRuleViolationError):
    """Raised when a book has no chapter a book digest batch would generate a digest for."""

    def __init__(self, book_id: int) -> None:
        super().__init__(
            rule="book_has_chapters_to_digest",
            message=f"Book {book_id} has no chapters to digest",
        )


class JobBatchFinishedError(BusinessRuleViolationError):
    """Raised when cancelling a batch whose jobs have all finished."""

    def __init__(self, batch_id: int, status: "JobBatchStatus") -> None:
        super().__init__(
            rule="job_batch_not_finished",
            message=f"Batch {batch_id} has already finished as {status.value}",
        )
