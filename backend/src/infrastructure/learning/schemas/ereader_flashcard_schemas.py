"""Pydantic schemas for the KOReader plugin's flashcard review."""

from collections.abc import Callable
from datetime import datetime as dt
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, Field, model_validator

from src.infrastructure.learning.schemas.flashcard_schemas import (
    FlashcardRatingLiteral,
    RatingPreviews,
)

MAX_DEVICE_REVIEWS = 1000


class EreaderFlashcard(BaseModel):
    """An active flashcard as the device caches it."""

    id: int
    question: str
    answer: str
    chapter_name: str | None = Field(
        ..., description="The flashcard's chapter, else its highlight's"
    )
    due: dt | None = Field(..., description="When the card is next due; null for a new card")
    previews: RatingPreviews = Field(..., description="Due dates for a rating given at fetched_at")


class EreaderFlashcards(BaseModel):
    """A book's active flashcards: due by fetched_at, then not yet due, then new."""

    review_at_session_start: bool = Field(
        ..., description="Whether the book's sessions start with a review"
    )
    fetched_at: dt
    flashcards: list[EreaderFlashcard]


def _without(key: str) -> Callable[[Any], Any]:
    def check(data: Any) -> Any:  # noqa: ANN401
        if isinstance(data, dict) and key in data:
            raise ValueError(f"an entry has either a rating or an action, not both ({key!r})")
        return data

    return check


class EreaderFlashcardRating(BaseModel):
    flashcard_id: int
    rating: FlashcardRatingLiteral
    reviewed_at: AwareDatetime

    _no_action = model_validator(mode="before")(_without("action"))


class EreaderFlashcardSuspend(BaseModel):
    flashcard_id: int
    action: Literal["suspend"]
    reviewed_at: AwareDatetime

    _no_rating = model_validator(mode="before")(_without("rating"))


class EreaderFlashcardReviewsRequest(BaseModel):
    """Ratings and suspends made on the device, oldest first."""

    reviews: list[EreaderFlashcardRating | EreaderFlashcardSuspend] = Field(
        ..., max_length=MAX_DEVICE_REVIEWS
    )


class EreaderFlashcardReviewsResponse(BaseModel):
    applied: int = Field(..., description="Entries recorded, re-sent duplicates included")
    ignored: int = Field(..., description="Entries for a card that is gone or suspended")
