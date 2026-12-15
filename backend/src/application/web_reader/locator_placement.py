"""Placing what the Web Reader sends in a book's EPUB."""

import asyncio
from dataclasses import dataclass
from datetime import datetime

import structlog

from src.application.reading.services.page_view_placement import place_between
from src.application.web_reader.locators import (
    Locator,
    LocatorNotFoundError,
    PlacementConfidence,
)
from src.application.web_reader.protocols.readium_opened_book import ReadiumOpenedBook
from src.domain.common.value_objects import BookId, Placement, XPointRange
from src.domain.reading.value_objects.page_view import PageViewRefusal
from src.domain.web_reader.exceptions import UnplaceableLocatorError

logger = structlog.get_logger(__name__)

# A highlight names one place: a quote found in several could place it over words never selected.
ACCEPTED_FOR_HIGHLIGHT = frozenset({PlacementConfidence.EXACT})

# A Page View is counted in characters: an approximate place miscounts them, and a quote
# found in several places may name words on another page.
ACCEPTED_FOR_PAGE_VIEW = frozenset({PlacementConfidence.EXACT})


@dataclass(frozen=True)
class LocatorPageView:
    """A Page View the Web Reader sends: quotes of its first and last words."""

    start: Locator
    end: Locator
    shown_at: datetime
    duration_ms: int


async def place_or_refuse(
    opened_book: ReadiumOpenedBook,
    locator: Locator,
    accepted: frozenset[PlacementConfidence],
    book_id: BookId,
) -> Placement:
    """Place a Locator the Web Reader sent, off the event loop, or refuse it.

    Raises:
        UnplaceableLocatorError: If the book does not hold the place the Locator
            names, or the placement's confidence is not one the caller accepts.
    """
    try:
        placed = await asyncio.to_thread(opened_book.place, locator)
    except LocatorNotFoundError as exc:
        logger.info(
            "refusing_unplaceable_locator",
            book_id=book_id.value,
            href=locator.href,
            fields=_fields_carried(locator),
            # The cause's type, not its message: the message quotes the book.
            reason=type(exc.__cause__).__name__,
        )
        raise UnplaceableLocatorError(str(exc)) from exc
    if placed.confidence not in accepted:
        logger.info(
            "refusing_placement_confidence",
            book_id=book_id.value,
            href=locator.href,
            confidence=placed.confidence.value,
        )
        raise UnplaceableLocatorError(
            f"the Locator was placed with too little confidence ({placed.confidence.value})"
        )
    return placed.placement


def place_locator_page_view(
    opened_book: ReadiumOpenedBook, page_view: LocatorPageView
) -> Placement | PageViewRefusal:
    """Where the book holds a Page View's first and last words, placed exactly."""
    first_words = _placed_for_page_view(opened_book, page_view.start)
    if isinstance(first_words, PageViewRefusal):
        return first_words
    last_words = _placed_for_page_view(opened_book, page_view.end)
    if isinstance(last_words, PageViewRefusal):
        return last_words
    return place_between(
        XPointRange(first_words.xpoints.start, last_words.xpoints.end),
        first_words.offsets.start,
        last_words.offsets.end,
    )


def _placed_for_page_view(
    opened_book: ReadiumOpenedBook, locator: Locator
) -> Placement | PageViewRefusal:
    try:
        placed = opened_book.place(locator)
    except LocatorNotFoundError:
        return PageViewRefusal.NOT_IN_BOOK
    if placed.confidence not in ACCEPTED_FOR_PAGE_VIEW:
        return PageViewRefusal.NOT_EXACT
    return placed.placement


def _fields_carried(locator: Locator) -> list[str]:
    """The names of the position fields a Locator carried, never their values."""
    return [
        *(f"locations.{name}" for name in locator.locations.to_dict()),
        *(f"text.{name}" for name in locator.text.to_dict()),
    ]
