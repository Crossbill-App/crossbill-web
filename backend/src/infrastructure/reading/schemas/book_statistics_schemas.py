"""Pydantic schemas for the book reading-statistics API response."""

from datetime import date as calendar_date
from datetime import datetime as dt

from pydantic import BaseModel, Field


class BookActivityDay(BaseModel):
    """One coloured square of the reading-activity grid."""

    date: calendar_date = Field(..., description="The calendar day, in the requested timezone")
    pages: int = Field(..., description="Standard pages of 1,500 characters read that day")
    level: int = Field(
        ...,
        description=(
            "Shade of the square, 1-4; a day of 0 pages still gets 1, and days without "
            "a Reading Session are omitted"
        ),
    )


class BookActivity(BaseModel):
    """A book's reading laid out day by day, for the activity grid.

    Sparse on purpose: ``days`` carries only the days with a Reading Session,
    oldest first, and the window the grid spans is ``window_start`` to
    ``window_end`` regardless. The client fills the gaps.
    """

    window_start: calendar_date = Field(..., description="First day of the window the grid spans")
    window_end: calendar_date = Field(..., description="Last day of the window the grid spans")
    days: list[BookActivityDay] = Field(
        ..., description="Days with a Reading Session, oldest first"
    )


class BookReadingStatistics(BaseModel):
    """Schema for what a book's Reading Sessions add up to.

    A field is null when there is nothing to compute it from, rather than zero:
    a book nobody has opened has no average Reading Session, and one with no reading
    offset is not at 0% -- it is unknown.
    """

    reading_session_count: int = Field(..., description="Reading Sessions recorded for the book")
    total_reading_seconds: int = Field(
        ..., description="Reading Time of every Reading Session of the book, in seconds"
    )
    average_reading_session_seconds: int | None = Field(
        None, description="Mean Reading Time of a Reading Session, in seconds"
    )
    first_reading_session_start: dt | None = Field(
        None, description="When the first Reading Session began"
    )
    last_reading_session_end: dt | None = Field(
        None, description="When the last Reading Session ended"
    )
    reading_span_days: int | None = Field(
        None,
        description=(
            "Calendar days from the first Reading Session to the last, counted inclusively "
            "in the requested timezone"
        ),
    )
    progress_percent: int | None = Field(
        None, description="How far through the book the reader has got, 0-100"
    )
    activity: BookActivity | None = Field(
        None,
        description=(
            "Daily reading activity for the grid, or null when no Reading Session falls inside "
            "the window"
        ),
    )
