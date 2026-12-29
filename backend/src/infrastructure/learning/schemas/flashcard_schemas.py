"""Pydantic schemas for Flashcard API request/response validation."""

from datetime import datetime as dt
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

FlashcardText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
FlashcardStatusLiteral = Literal["active", "suspended"]
FlashcardOriginLiteral = Literal["manual", "generated"]
FlashcardRatingLiteral = Literal["again", "hard", "good", "easy"]
CreatedFlashcardOrigin = Annotated[
    FlashcardOriginLiteral,
    Field(description="generated for a suggestion saved unchanged; fixed at creation"),
]


class Flashcard(BaseModel):
    """Schema for Flashcard response (without embedded highlight)."""

    id: int
    user_id: int
    book_id: int
    highlight_id: int | None
    chapter_id: int | None = None
    note_id: int | None = None

    question: str = Field(..., min_length=1, description="Question text for the flashcard")
    answer: str = Field(..., min_length=1, description="Answer text for the flashcard")
    status: FlashcardStatusLiteral = Field(
        ..., description="A suspended flashcard is never due and takes no reviews"
    )
    origin: FlashcardOriginLiteral = Field(..., description="Written by the reader or generated")
    due: dt | None = Field(
        ..., description="When the flashcard is next due; null until first reviewed"
    )
    last_review: dt | None = Field(..., description="When the flashcard was last reviewed")

    model_config = {"from_attributes": True}


class RatingPreviews(BaseModel):
    """When the flashcard would next be due after each rating given now."""

    again: dt
    hard: dt
    good: dt
    easy: dt


class DueFlashcard(Flashcard):
    """A Due Flashcard with its book, chapter and source, and its rating previews."""

    book_title: str
    chapter_name: str | None = Field(
        ..., description="The flashcard's chapter, else its highlight's"
    )
    highlight_text: str | None = Field(
        ..., description="Text of the highlight the flashcard came from"
    )
    note_title: str | None = Field(..., description="Title of the note the flashcard came from")
    previews: RatingPreviews


class BookWithDueFlashcards(BaseModel):
    """A book that has Due Flashcards."""

    id: int
    title: str
    cover_file: str | None = Field(..., description="Cover image filename (UUID.jpg) or null")
    cover_blurhash: str | None = Field(..., description="Blurhash of the cover, or null")

    model_config = {"from_attributes": True}


class BooksWithDueFlashcards(BaseModel):
    """Every book that has Due Flashcards, and how many are due in total."""

    total: int = Field(..., description="Due Flashcards across all the books")
    books: list[BookWithDueFlashcards]

    model_config = {"from_attributes": True}


class FlashcardCreateRequest(BaseModel):
    """Schema for creating a new flashcard."""

    question: FlashcardText = Field(..., description="Question text for the flashcard")
    answer: FlashcardText = Field(..., description="Answer text for the flashcard")
    chapter_id: int | None = Field(None, description="Optional chapter ID to associate with")
    origin: CreatedFlashcardOrigin = "manual"


class NoteFlashcardCreateRequest(BaseModel):
    """Schema for creating a new flashcard linked to a note."""

    question: FlashcardText = Field(..., description="Question text for the flashcard")
    answer: FlashcardText = Field(..., description="Answer text for the flashcard")
    book_id: int | None = Field(
        None,
        description=(
            "Book (must be linked to the note) to file the flashcard under; "
            "defaults to the note's first book"
        ),
    )
    origin: CreatedFlashcardOrigin = "manual"


class FlashcardCreateResponse(BaseModel):
    """Schema for flashcard creation response."""

    success: bool = Field(..., description="Whether the creation was successful")
    message: str = Field(..., description="Response message")
    flashcard: Flashcard = Field(..., description="Created flashcard")


class FlashcardUpdateRequest(BaseModel):
    """Schema for updating a flashcard."""

    question: FlashcardText | None = Field(None, description="New question text")
    answer: FlashcardText | None = Field(None, description="New answer text")


class FlashcardUpdateResponse(BaseModel):
    """Schema for flashcard update response."""

    success: bool = Field(..., description="Whether the update was successful")
    message: str = Field(..., description="Response message")
    flashcard: Flashcard = Field(..., description="Updated flashcard")


class FlashcardSuggestionItem(BaseModel):
    """Schema for a single AI-generated flashcard suggestion."""

    question: str = Field(..., description="Suggested question for flashcard")
    answer: str = Field(..., description="Suggested answer for flashcard")


class ChapterFlashcardSuggestions(BaseModel):
    """Schema for a chapter's AI-generated flashcard suggestions, by kind."""

    terms: list[FlashcardSuggestionItem] = Field(
        ...,
        description="At most four suggestions that each ask what a term the chapter teaches "
        "means; empty when the chapter teaches none",
    )
    ideas: list[FlashcardSuggestionItem] = Field(
        ...,
        description="At most four suggestions about the chapter's claims, mechanisms, "
        "distinctions, causes and effects",
    )


class FlashcardReviewRequest(BaseModel):
    """Schema for recording a review of a flashcard."""

    rating: FlashcardRatingLiteral = Field(..., description="How well the flashcard was recalled")
    reviewed_at: AwareDatetime = Field(..., description="When the reader gave the rating")


class FlashcardStatusRequest(BaseModel):
    """Schema for suspending or unsuspending a flashcard."""

    status: FlashcardStatusLiteral
