"""Pydantic schemas for Reading Session API request/response validation."""

from datetime import UTC
from datetime import datetime as dt
from typing import TYPE_CHECKING, Annotated

from pydantic import AfterValidator, BaseModel, Field

if TYPE_CHECKING:
    # Import at runtime is handled below to avoid circular imports
    pass


def _as_utc(value: dt) -> dt:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


_UtcDatetime = Annotated[dt, AfterValidator(_as_utc)]


class ReadingSessionBase(BaseModel):
    """Base schema for ReadingSession."""

    book_id: int
    device_id: str
    content_hash: str
    start_time: dt = Field(..., description="Reading Session start timestamp")
    end_time: dt = Field(..., description="Reading Session end timestamp")


class StandardPageRange(BaseModel):
    """Standard pages of 1,500 characters, numbered from 1."""

    first: int = Field(..., ge=1, description="First page, included")
    last: int = Field(..., ge=1, description="Last page, included")


# Import Highlight after ReadingSessionBase is defined to avoid circular import issues
from src.infrastructure.reading.schemas.highlight_schemas import (  # noqa: E402
    Highlight,
    PushDeviceId,
)


class ReadingSession(ReadingSessionBase):
    """Schema for ReadingSession response."""

    id: int
    reading_seconds: int = Field(
        ...,
        ge=0,
        description=(
            "Reading Time in whole seconds: how long the Reading Session's Page Views were on "
            "screen, summed, whether or not they stayed long enough to read"
        ),
    )
    pages_read: int = Field(
        ...,
        ge=0,
        description=(
            "Standard pages of 1,500 characters the Reading Session had on screen long enough "
            "to read, each counted once"
        ),
    )
    read_ranges: list[StandardPageRange] = Field(
        ..., description="The standard pages read, as ranges in book order"
    )
    created_at: dt
    highlights: list[Highlight] = Field(
        ..., description="Highlights that appear within this Reading Session"
    )

    model_config = {"from_attributes": True}


class PageViewPushItem(BaseModel):
    """Schema for one Page View of a pushed Reading Session."""

    start_xpoint: str = Field(..., description="Where the text on screen starts (xpoint string)")
    end_xpoint: str = Field(..., description="Where the text on screen ends (xpoint string)")
    shown_at: _UtcDatetime = Field(..., description="When the page appeared on screen")
    duration_seconds: int = Field(..., description="How long the page stayed on screen")


class ReadingSessionPushItem(BaseModel):
    """Schema for a single Reading Session in a Push."""

    start_time: _UtcDatetime = Field(..., description="Reading Session start timestamp")
    end_time: _UtcDatetime = Field(..., description="Reading Session end timestamp")
    device_id: PushDeviceId = Field(..., min_length=1, description="Device identifier")
    page_views: list[PageViewPushItem] = Field(
        ...,
        min_length=1,
        description=(
            "The Reading Session's Page Views. One that cannot be placed in the "
            "book, or lasts longer than a day, is refused; a Reading Session left with "
            "none is refused. The Reading Session stopped at the start of the one shown last."
        ),
    )


class ReadingSessionPushRequest(BaseModel):
    """Schema for a Push of one book's Reading Sessions from KOReader."""

    ereader_book_id: str = Field(
        ...,
        min_length=1,
        max_length=255,
        validation_alias="client_book_id",
        description="The E-reader Book ID: the id the e-reader names the book by",
    )
    sessions: list[ReadingSessionPushItem] = Field(
        ..., min_length=1, description="List of Reading Sessions for this book"
    )


class ReadingSessionPushResponse(BaseModel):
    """Schema for the response to a Push of Reading Sessions.

    A body that fails validation is answered with 422 instead, and nothing is stored.
    """

    message: str = Field(..., description="Response message")
    book_id: int = Field(..., description="ID of the book for these Reading Sessions")
    created_count: int = Field(0, description="Number of Reading Sessions created")
    skipped_duplicate_count: int = Field(
        0, description="Number of Duplicates: Reading Sessions already stored"
    )
    refused_count: int = Field(
        0,
        description=(
            "Reading Sessions not stored: ending before they start, without a Page View the book "
            "can place, or whose placed Page Views were on screen for less than the "
            "minimum. Sending them again changes nothing."
        ),
    )
