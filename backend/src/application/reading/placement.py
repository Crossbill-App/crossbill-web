"""Placing what a reader reports in a book, shared by every reader that reports it."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime

import structlog

from src.application.library.locations import Locator
from src.application.library.protocols.book_locations_service import BookLocations
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import XPointRange
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.session_offsets import ReadingPlace

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Stop:
    """Where a reader stopped, with the caret Locator there when one can be written."""

    place: ReadingPlace
    locator: Locator | None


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


def stopping_place(book_locations: BookLocations, page_views: Sequence[PageView]) -> Stop | None:
    """The start of the Page View shown last, or ``None`` when there is no Page View.

    The last shown rather than the furthest in the book: a reader can stop behind where
    they began. A Locator that will not derive leaves the Stop without one, never a
    failed sync.
    """
    if not page_views:
        return None
    last = max(page_views, key=lambda page_view: page_view.shown_at)
    xpoint = last.xpoints.start
    try:
        caret = book_locations.caret_at(xpoint)
    except Exception:
        logger.exception("stopping_place_derivation_failed", xpoint=xpoint.to_string())
        caret = None
    if caret is None:
        # The Page View's start offset comes from the resolve that placed it.
        return Stop(ReadingPlace(xpoint, last.offsets.start), None)
    return Stop(ReadingPlace(xpoint, caret.offset), caret.locator)
