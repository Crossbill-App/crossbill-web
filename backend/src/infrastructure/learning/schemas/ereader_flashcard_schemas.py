"""Pydantic schemas for the KOReader plugin's flashcard review."""

from datetime import datetime as dt
from typing import Annotated, Any, Literal

from pydantic import AwareDatetime, BaseModel, Discriminator, Field, Tag

from src.infrastructure.learning.schemas.flashcard_schemas import (
    FlashcardRatingLiteral,
    RatingPreviews,
)

MAX_EREADER_REVIEWS = 1000


class EreaderFlashcard(BaseModel):
    """An active flashcard as the e-reader caches it."""

    id: int
    question: str
    answer: str
    chapter_name: str | None = Field(
        ..., description="The flashcard's chapter, else its highlight's"
    )
    due: dt | None = Field(
        ..., description="When the flashcard is next due; null for a new flashcard"
    )
    previews: RatingPreviews = Field(..., description="Due dates for a rating given at fetched_at")


class EreaderFlashcards(BaseModel):
    """A book's active flashcards: due by fetched_at, then not yet due, then new."""

    review_at_session_start: bool = Field(
        ..., description="Whether the book's Reading Sessions start with a review"
    )
    fetched_at: dt
    flashcards: list[EreaderFlashcard]


class EreaderFlashcardReviewItem(BaseModel):
    flashcard_id: int
    rating: FlashcardRatingLiteral
    reviewed_at: AwareDatetime


class EreaderFlashcardSuspendItem(BaseModel):
    flashcard_id: int
    action: Literal["suspend"]


def _entry_kind(entry: Any) -> str | None:  # noqa: ANN401
    keys = entry.keys() if isinstance(entry, dict) else vars(entry).keys()
    if "rating" in keys and "action" not in keys:
        return "rating"
    if "action" in keys and "rating" not in keys:
        return "suspend"
    return None


EreaderFlashcardEntry = Annotated[
    Annotated[EreaderFlashcardReviewItem, Tag("rating")]
    | Annotated[EreaderFlashcardSuspendItem, Tag("suspend")],
    Discriminator(_entry_kind),
]


class EreaderFlashcardReviewsRequest(BaseModel):
    """Ratings and suspends made on the e-reader, oldest first."""

    reviews: list[EreaderFlashcardEntry] = Field(..., max_length=MAX_EREADER_REVIEWS)


class EreaderFlashcardReviewsResponse(BaseModel):
    applied: int = Field(..., description="Entries recorded, re-sent duplicates included")
    ignored: int = Field(..., description="Entries for a flashcard that is gone or suspended")
