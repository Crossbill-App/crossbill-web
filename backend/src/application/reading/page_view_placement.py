"""Placing a Page View in a book, shared by every reader that reports them."""

from datetime import datetime

from src.application.library.protocols.book_offsets_service import BookOffsets
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import XPoint, XPointRange
from src.domain.reading.value_objects.page_view import PageView


def place_page_view(
    book_offsets: BookOffsets,
    start_xpoint: XPoint,
    end_xpoint: XPoint,
    shown_at: datetime,
    duration_ms: int,
) -> PageView | None:
    """Place a Page View by its xpoints, or ``None`` if they do not resolve or it is malformed."""
    try:
        xpoints = XPointRange(start_xpoint, end_xpoint)
    except ValueError:
        return None
    offsets = book_offsets.range_of(xpoints)
    if offsets is None:
        return None
    try:
        return PageView(
            start_xpoint=start_xpoint,
            end_xpoint=end_xpoint,
            offsets=offsets,
            shown_at=shown_at,
            duration_ms=duration_ms,
        )
    except DomainError:
        return None
