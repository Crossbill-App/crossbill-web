"""Placing what a reader reports in a book, shared by every reader that reports it."""

from collections.abc import Sequence
from dataclasses import dataclass

from src.application.library.locations import Locator
from src.application.library.protocols.book_locations_service import BookLocations
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.reading_place import ReadingPlace


@dataclass(frozen=True)
class Stop:
    """Where a reader stopped, and the Locator of that place."""

    place: ReadingPlace
    locator: Locator


def stopping_place(book_locations: BookLocations, page_views: Sequence[PageView]) -> Stop | None:
    """The start of the Page View shown last, or ``None`` when there is no Page View.

    The last shown rather than the furthest in the book: a reader can stop behind where
    they began.
    """
    if not page_views:
        return None
    last = max(page_views, key=lambda page_view: page_view.shown_at)
    xpoint = last.xpoints.start
    caret = book_locations.caret_at(xpoint)
    if caret is None:
        # Unreachable: the resolve that placed the Page View placed this xpoint.
        raise ValueError(f"A placed Page View starts where the book has no place: {xpoint}")
    return Stop(ReadingPlace(xpoint, caret.offset), caret.locator)
