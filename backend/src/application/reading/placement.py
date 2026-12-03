"""Placing what a reader reports in a book, shared by every reader that reports it."""

from datetime import datetime

from src.application.library.protocols.book_locations_service import BookLocations
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import XPointRange
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.session_offsets import SessionOffsets


def place_page_view(
    book_locations: BookLocations,
    xpoints: XPointRange,
    shown_at: datetime,
    duration_ms: int,
) -> PageView | None:
    """Place a Page View by its xpoints, or ``None`` if they do not resolve or it is malformed."""
    offsets = book_locations.range_of(xpoints)
    if offsets is None:
        return None
    try:
        return PageView(
            xpoints=xpoints, offsets=offsets, shown_at=shown_at, duration_ms=duration_ms
        )
    except DomainError:
        return None


def place_session(book_locations: BookLocations, xpoints: XPointRange) -> SessionOffsets | None:
    """Place a session's two ends, or ``None`` if either names no place in the book.

    Each end is resolved on its own, because a session can end behind where it began.
    """
    start, end = book_locations.offset_of(xpoints.start), book_locations.offset_of(xpoints.end)
    if start is None or end is None:
        return None
    return SessionOffsets(start=start, end=end)
