"""Pydantic schemas for Book API request/response validation."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator
from pydantic.json_schema import SkipJsonSchema

from src.domain.library.entities.book import (
    MAX_AUTHORS_LENGTH,
    MAX_DESCRIPTION_LENGTH,
    MAX_RATING,
    MAX_TITLE_LENGTH,
    MIN_RATING,
    RATING_STEP,
)
from src.infrastructure.reading.schemas.highlight_schemas import ReadingStageLiteral

ReadingStageFilter = ReadingStageLiteral | Literal["no_stage"]


class BookReadingStageUpdateRequest(BaseModel):
    """Schema for updating a book's manual reading stage."""

    reading_stage: ReadingStageLiteral | None = Field(
        None, description="Reading stage, or null to clear it"
    )


class BookUpdateRequest(BaseModel):
    """Partial update of a book's own fields.

    An omitted field is left untouched: the router reads `model_fields_set`,
    so never give a field a non-None default.
    """

    # This schema's semantics are defined entirely by which keys are present
    # (see `model_fields_set` above), so an unrecognised key — e.g. a typo'd
    # field name, or a field not yet supported by this endpoint — must fail
    # loudly rather than parse to an empty `model_fields_set` and silently
    # no-op with a 204.
    model_config = ConfigDict(extra="forbid")

    description: str | None = Field(
        None,
        max_length=MAX_DESCRIPTION_LENGTH,
        description="Book description in Markdown, or null to clear it",
    )
    review_at_session_start: bool | SkipJsonSchema[None] = Field(
        None, description="Review due flashcards when a reading session starts"
    )
    rating: float | None = Field(
        None,
        ge=MIN_RATING,
        le=MAX_RATING,
        multiple_of=RATING_STEP,
        description="Book Rating in stars, in half steps, or null to clear it",
    )

    @field_validator("review_at_session_start")
    @classmethod
    def _reject_null_switch(cls, value: bool | None) -> bool:
        if value is None:
            raise ValueError("must be true or false")
        return value


class BookBase(BaseModel):
    """Base schema for Book."""

    title: str = Field(..., min_length=1, max_length=MAX_TITLE_LENGTH, description="Book title")
    authors: str | None = Field(
        None, max_length=MAX_AUTHORS_LENGTH, description="Book authors, one per line"
    )
    isbn: str | None = Field(None, max_length=20, description="Book ISBN")
    description: str | None = Field(None, description="Book description from the EPUB's metadata")
    language: str | None = Field(
        None, max_length=10, description="Language code from the EPUB's metadata"
    )
    page_count: int | None = Field(
        None, ge=1, description="Total page count from the EPUB's metadata"
    )


class Book(BookBase):
    """Schema for Book response."""

    id: int
    ereader_book_id: str | None = None
    created_at: datetime
    updated_at: datetime
    last_viewed: datetime | None = None

    model_config = {"from_attributes": True}


class BookWithHighlightCount(BaseModel):
    """Schema for Book with highlight, flashcard and note counts."""

    id: int
    ereader_book_id: str | None = None
    title: str
    authors: str | None
    isbn: str | None
    cover_file: str | None = Field(None, description="Cover image filename (UUID.jpg) or null")
    cover_blurhash: str | None = Field(None, description="Blurhash string for cover placeholder")
    description: str | None = None
    language: str | None = None
    page_count: int | None = None
    highlight_count: int = Field(..., ge=0, description="Number of highlights for this book")
    flashcard_count: int = Field(0, ge=0, description="Number of flashcards for this book")
    note_count: int = Field(0, ge=0, description="Number of notes for this book, gists aside")
    reading_stage: ReadingStageLiteral | None = Field(
        None, description="The Reading Stage the user set for this book, or null if unset"
    )
    rating: float | None = Field(
        None, description="The user's Book Rating in stars, 0.5 to 5, or null if not rated"
    )
    created_at: datetime
    updated_at: datetime
    last_viewed: datetime | None = None
    last_synced: datetime | None = Field(
        None, description="When an e-reader last successfully sent data for this book"
    )

    model_config = {"from_attributes": True}


class EreaderBookMetadata(BaseModel):
    """Schema for the basic information an e-reader gets about a book in the library."""

    book_id: int = Field(..., description="Internal book ID")
    title: str = Field(..., description="Book title")
    authors: str | None = Field(None, description="Book authors, one per line")
    cover_file: str | None = Field(None, description="Cover image filename (UUID.jpg) or null")
    cover_blurhash: str | None = Field(None, description="Blurhash string for cover placeholder")
