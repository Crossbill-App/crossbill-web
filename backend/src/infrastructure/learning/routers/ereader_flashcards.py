"""KOReader plugin routes for reviewing a book's flashcards on the device."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, status

from src.application.learning.commands.flashcards.record_device_flashcard_reviews_use_case import (
    DeviceRating,
    DeviceSuspend,
    RecordDeviceFlashcardReviewsUseCase,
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
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas.ereader_flashcard_schemas import (
    EreaderFlashcard,
    EreaderFlashcardRating,
    EreaderFlashcardReviewsRequest,
    EreaderFlashcardReviewsResponse,
    EreaderFlashcards,
    EreaderFlashcardSuspend,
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
    client_book_id: str,
    current_user: Annotated[User, Depends(get_current_user)],
    now: Annotated[datetime, Depends(reader_now)],
    use_case: GetEreaderBookFlashcardsUseCase = Depends(
        inject_use_case(container.learning.get_ereader_book_flashcards_use_case)
    ),
) -> EreaderFlashcards:
    """Every active flashcard of a book, for the device to review when a Reading Session
    starts.

    The device shows a new card, or one whose `due` has passed by its own clock.
    Raises 404 if no book matches client_book_id.
    """
    view = await use_case.get_flashcards(client_book_id, current_user.id, now)
    return EreaderFlashcards(
        review_at_session_start=view.review_at_session_start,
        fetched_at=now,
        flashcards=[
            build_queued_flashcard_schema(card, EreaderFlashcard) for card in view.flashcards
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
    use_case: RecordDeviceFlashcardReviewsUseCase = Depends(
        inject_use_case(container.learning.record_device_flashcard_reviews_use_case)
    ),
) -> EreaderFlashcardReviewsResponse:
    """Record the ratings and suspends the device queued; a re-sent entry changes nothing."""
    applied = await use_case.record(
        current_user.id.value, [_device_entry(entry) for entry in request.reviews]
    )
    return EreaderFlashcardReviewsResponse(applied=applied, ignored=len(request.reviews) - applied)


def _device_entry(
    entry: EreaderFlashcardRating | EreaderFlashcardSuspend,
) -> DeviceRating | DeviceSuspend:
    if isinstance(entry, EreaderFlashcardSuspend):
        return DeviceSuspend(flashcard_id=entry.flashcard_id)
    return DeviceRating(
        flashcard_id=entry.flashcard_id,
        review=FlashcardReview(rating=FlashcardRating(entry.rating), reviewed_at=entry.reviewed_at),
    )
