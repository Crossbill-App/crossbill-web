"""KOReader plugin routes for reviewing a book's flashcards on the e-reader."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.application.learning.commands.flashcards.record_ereader_flashcard_reviews_use_case import (
    EreaderFlashcardReview,
    EreaderFlashcardSuspend,
    RecordEreaderFlashcardReviewsUseCase,
)
from src.application.learning.queries.get_ereader_book_flashcards_use_case import (
    GetEreaderBookFlashcardsUseCase,
)
from src.core import container
from src.domain.identity.entities.user import User
from src.domain.learning.value_objects.flashcard_review import FlashcardRating, FlashcardReview
from src.infrastructure.common.client_version import (
    UPGRADE_REQUIRED_RESPONSES,
    require_koreader_plugin,
)
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.ereader_book_id import EreaderBookIdPath
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas.ereader_flashcard_schemas import (
    EreaderFlashcard,
    EreaderFlashcardReviewItem,
    EreaderFlashcardReviewsRequest,
    EreaderFlashcardReviewsResponse,
    EreaderFlashcards,
    EreaderFlashcardSuspendItem,
)
from src.infrastructure.learning.schemas.flashcard_builders import build_queued_flashcard_schema
from src.infrastructure.reading.routers.reader_clock import reader_now

router = APIRouter(
    prefix="/ereader",
    tags=["ereader"],
    dependencies=[Depends(require_koreader_plugin)],
    responses=UPGRADE_REQUIRED_RESPONSES,
)


@router.get(
    "/books/{client_book_id}/flashcards",
    response_model=EreaderFlashcards,
    status_code=status.HTTP_200_OK,
)
async def get_ereader_book_flashcards(
    ereader_book_id: EreaderBookIdPath,
    current_user: Annotated[User, Depends(get_current_user)],
    now: Annotated[datetime, Depends(reader_now)],
    use_case: GetEreaderBookFlashcardsUseCase = Depends(
        inject_use_case(container.learning.get_ereader_book_flashcards_use_case)
    ),
) -> EreaderFlashcards:
    """Every active flashcard of a book, for the e-reader to review as a Reading Session starts.

    The e-reader shows a new flashcard, or one whose `due` has passed by its own clock.
    Raises 404 if no book has this E-reader Book ID.
    """
    view = await use_case.get_flashcards(ereader_book_id, current_user.id, now)
    return EreaderFlashcards(
        review_at_session_start=view.review_at_session_start,
        fetched_at=now,
        flashcards=[
            build_queued_flashcard_schema(flashcard, EreaderFlashcard)
            for flashcard in view.flashcards
        ],
    )


@router.post(
    "/flashcard_reviews",
    response_model=EreaderFlashcardReviewsResponse,
    status_code=status.HTTP_200_OK,
)
async def record_ereader_flashcard_reviews(
    request: EreaderFlashcardReviewsRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: RecordEreaderFlashcardReviewsUseCase = Depends(
        inject_use_case(container.learning.record_ereader_flashcard_reviews_use_case)
    ),
) -> EreaderFlashcardReviewsResponse:
    """Record the ratings and suspends the e-reader queued; a re-sent entry changes nothing."""
    applied = await use_case.record(
        current_user.id.value, [_ereader_entry(entry) for entry in request.reviews]
    )
    return EreaderFlashcardReviewsResponse(applied=applied, ignored=len(request.reviews) - applied)


def _ereader_entry(
    entry: EreaderFlashcardReviewItem | EreaderFlashcardSuspendItem,
) -> EreaderFlashcardReview | EreaderFlashcardSuspend:
    if isinstance(entry, EreaderFlashcardSuspendItem):
        return EreaderFlashcardSuspend(flashcard_id=entry.flashcard_id)
    return EreaderFlashcardReview(
        flashcard_id=entry.flashcard_id,
        review=FlashcardReview(rating=FlashcardRating(entry.rating), reviewed_at=entry.reviewed_at),
    )
