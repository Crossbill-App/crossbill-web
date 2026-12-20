"""API router for job batch management."""

from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status

from src.application.jobs.commands.cancel_job_batch_use_case import CancelJobBatchUseCase
from src.application.jobs.commands.enqueue_book_digests_use_case import (
    EnqueueBookDigestsUseCase,
)
from src.application.jobs.queries.get_active_book_batch_use_case import (
    GetActiveBookBatchUseCase,
)
from src.application.jobs.queries.get_job_batch_use_case import GetJobBatchUseCase
from src.core import container
from src.domain.common.value_objects.ids import BookId, JobBatchId, UserId
from src.domain.identity import User
from src.domain.jobs.entities.job_batch import JobBatchType
from src.infrastructure.common.dependencies import require_ai_enabled
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.jobs.schemas.job_batch_schemas import (
    JobBatchResponse,
    batch_to_response,
    view_to_response,
)

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post(
    "/books/{book_id}/digests",
    response_model=JobBatchResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
@require_ai_enabled
async def enqueue_book_digests(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    regenerate_existing: bool = False,
    use_case: EnqueueBookDigestsUseCase = Depends(
        inject_use_case(container.jobs.enqueue_book_digests_use_case)
    ),
) -> JobBatchResponse:
    """Enqueue digest generation for a book, optionally regenerating existing digests."""
    batch = await use_case.execute(
        BookId(book_id),
        UserId(current_user.id.value),
        regenerate_existing=regenerate_existing,
    )
    return batch_to_response(batch)


@router.get(
    "/books/{book_id}/digests",
    response_model=JobBatchResponse | None,
    status_code=status.HTTP_200_OK,
)
async def get_active_book_digest_batch(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetActiveBookBatchUseCase = Depends(
        inject_use_case(container.jobs.get_active_book_batch_use_case)
    ),
) -> JobBatchResponse | None:
    """Get the active book digest batch for a book, if any."""
    view = await use_case.execute(
        BookId(book_id),
        UserId(current_user.id.value),
        JobBatchType.CHAPTER_DIGEST,
    )
    return view_to_response(view) if view else None


@router.get(
    "/batches/{batch_id}",
    response_model=JobBatchResponse,
    status_code=status.HTTP_200_OK,
)
async def get_job_batch(
    batch_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetJobBatchUseCase = Depends(inject_use_case(container.jobs.get_job_batch_use_case)),
) -> JobBatchResponse:
    """Get job batch status."""
    view = await use_case.execute(
        JobBatchId(batch_id),
        UserId(current_user.id.value),
    )
    return view_to_response(view)


@router.delete(
    "/batches/{batch_id}",
    response_model=JobBatchResponse,
    status_code=status.HTTP_200_OK,
)
async def cancel_job_batch(
    batch_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: CancelJobBatchUseCase = Depends(
        inject_use_case(container.jobs.cancel_job_batch_use_case)
    ),
) -> JobBatchResponse:
    """Cancel a job batch and abort all pending/active jobs."""
    batch = await use_case.execute(
        JobBatchId(batch_id),
        UserId(current_user.id.value),
    )
    return batch_to_response(batch)
