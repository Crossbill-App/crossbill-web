"""Pydantic schemas for Reading Session API request/response validation."""

from datetime import UTC
from datetime import datetime as dt
from typing import TYPE_CHECKING, Annotated, Self

from pydantic import AfterValidator, BaseModel, Field, model_validator

if TYPE_CHECKING:
    # Import at runtime is handled below to avoid circular imports
    pass


def _as_utc(value: dt) -> dt:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


_SyncDatetime = Annotated[dt, AfterValidator(_as_utc)]


class ReadingSessionBase(BaseModel):
    """Base schema for ReadingSession."""

    book_id: int
    device_id: str | None
    content_hash: str
    start_time: dt = Field(..., description="Session start timestamp")
    end_time: dt = Field(..., description="Session end timestamp")


class StandardPageRange(BaseModel):
    """Standard pages of 1,500 characters, numbered from 1."""

    first: int = Field(..., ge=1, description="First page, included")
    last: int = Field(..., ge=1, description="Last page, included")


# Import Highlight after ReadingSessionBase is defined to avoid circular import issues
from src.infrastructure.reading.schemas.highlight_schemas import Highlight  # noqa: E402


class ReadingSession(ReadingSessionBase):
    """Schema for ReadingSession response."""

    id: int
    pages_read: int = Field(
        ...,
        ge=0,
        description=(
            "Standard pages of 1,500 characters the session had on screen long enough "
            "to read, each counted once"
        ),
    )
    read_ranges: list[StandardPageRange] = Field(
        ..., description="The standard pages read, as ranges in book order"
    )
    created_at: dt
    highlights: list[Highlight] = Field(
        ..., description="Highlights that appear within this reading session"
    )

    model_config = {"from_attributes": True}


class PageViewSyncItem(BaseModel):
    """Schema for one Page View of a synced reading session."""

    start_xpoint: str = Field(..., description="Where the text on screen starts (xpoint string)")
    end_xpoint: str = Field(..., description="Where the text on screen ends (xpoint string)")
    shown_at: _SyncDatetime = Field(..., description="When the page appeared on screen")
    duration_seconds: int = Field(..., description="How long the page stayed on screen")


class ReadingSessionSyncItem(BaseModel):
    """Schema for a single reading session in the sync request."""

    start_time: _SyncDatetime = Field(..., description="Session start timestamp")
    end_time: _SyncDatetime = Field(..., description="Session end timestamp")
    start_xpoint: str | None = Field(None, description="Start position (xpoint string)")
    end_xpoint: str | None = Field(None, description="End position (xpoint string)")
    start_page: int | None = Field(None, ge=0, description="Start page number")
    end_page: int | None = Field(None, ge=0, description="End page number")
    device_id: str | None = Field(None, max_length=100, description="Device identifier")
    page_views: list[PageViewSyncItem] = Field(
        default_factory=list,
        description=(
            "Pages on screen during the session. One that does not resolve in the "
            "book, or lasts longer than a day, is dropped."
        ),
    )

    @model_validator(mode="after")
    def check_position_fields(self) -> Self:
        """Validate that at least one position type is provided."""
        has_xpoint = self.start_xpoint is not None and self.end_xpoint is not None
        has_page = self.start_page is not None and self.end_page is not None

        if not has_xpoint and not has_page:
            raise ValueError(
                "You must define at least either (start_xpoint & end_xpoint) "
                "or (start_page & end_page)."
            )
        return self


class ReadingSessionSyncRequest(BaseModel):
    """Schema for syncing reading sessions from KOReader."""

    client_book_id: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Client-provided stable book identifier for deduplication",
    )
    sessions: list[ReadingSessionSyncItem] = Field(
        ..., min_length=1, description="List of reading sessions for this book"
    )


class ReadingSessionSyncResponse(BaseModel):
    """Schema for reading session sync response.

    Note: If any session is invalid,
    the entire request fails with 422 and this response is never returned.
    """

    success: bool = Field(..., description="Whether the sync was successful (always True)")
    message: str = Field(..., description="Response message")
    book_id: int = Field(..., description="ID of the book for these sessions")
    created_count: int = Field(0, description="Number of sessions created")
    skipped_duplicate_count: int = Field(0, description="Sessions skipped because already synced")
