"""Placing what the browser sends in a book's EPUB."""

import asyncio
from dataclasses import dataclass
from datetime import datetime

import structlog

from src.application.reading.services.page_view_placement import PageViewPlace, PageViewRefusal
from src.application.web_reader.locators import (
    Locator,
    LocatorNotFoundError,
    Placement,
    PlacementConfidence,
)
from src.application.web_reader.protocols.readium_book_locations import ReadiumBookLocations
from src.domain.common.value_objects import BookId, CharacterRange, XPointRange
from src.domain.web_reader.exceptions import UnresolvablePositionError

logger = structlog.get_logger(__name__)

# A page turn arrives as a progression alone, which only ever places approximately;
# a quote found in several places says nothing of where the reader is.
ACCEPTED_FOR_POSITION = frozenset({PlacementConfidence.EXACT, PlacementConfidence.APPROXIMATE})

# A highlight names one place: a quote found in several could anchor it over words never selected.
ACCEPTED_FOR_HIGHLIGHT = frozenset({PlacementConfidence.EXACT})

# A Page View is counted in characters: an approximate place miscounts them, and a quote
# found in several places may name words on another page.
ACCEPTED_FOR_PAGE_VIEW = frozenset({PlacementConfidence.EXACT})


@dataclass(frozen=True)
class LocatorPageView:
    """A screen the Web Reader reports: quotes of its first and last words."""

    start: Locator
    end: Locator
    shown_at: datetime
    duration_ms: int


async def place_or_refuse(
    book_locations: ReadiumBookLocations,
    locator: Locator,
    accepted: frozenset[PlacementConfidence],
    book_id: BookId,
) -> Placement:
    """Place a Locator the browser sent, off the event loop, or refuse it.

    Raises:
        UnresolvablePositionError: If the book does not hold the place the Locator
            names, or the placement's confidence is not one the caller accepts.
    """
    try:
        placement = await asyncio.to_thread(book_locations.place, locator)
    except LocatorNotFoundError as exc:
        logger.info(
            "refusing_unplaceable_locator",
            book_id=book_id.value,
            href=locator.href,
            fields=_fields_carried(locator),
            # The cause's type, not its message: the message quotes the book.
            reason=type(exc.__cause__).__name__,
        )
        raise UnresolvablePositionError(str(exc)) from exc
    if placement.confidence not in accepted:
        logger.info(
            "refusing_weak_placement",
            book_id=book_id.value,
            href=locator.href,
            confidence=placement.confidence.value,
        )
        raise UnresolvablePositionError(
            f"the Locator matched too weakly ({placement.confidence.value})"
        )
    return placement


def place_locator_page_view(
    book_locations: ReadiumBookLocations, report: LocatorPageView
) -> PageViewPlace | PageViewRefusal:
    """Where the book holds a Page View's first and last words, placed exactly."""
    first_words = _placed_for_page_view(book_locations, report.start)
    if isinstance(first_words, PageViewRefusal):
        return first_words
    last_words = _placed_for_page_view(book_locations, report.end)
    if isinstance(last_words, PageViewRefusal):
        return last_words
    if last_words.offsets.end < first_words.offsets.start:
        return PageViewRefusal.END_BEFORE_START
    return PageViewPlace(
        XPointRange(first_words.xpoints.start, last_words.xpoints.end),
        CharacterRange(first_words.offsets.start, last_words.offsets.end),
    )


def _placed_for_page_view(
    book_locations: ReadiumBookLocations, locator: Locator
) -> Placement | PageViewRefusal:
    try:
        placement = book_locations.place(locator)
    except LocatorNotFoundError:
        return PageViewRefusal.NOT_IN_BOOK
    if placement.confidence not in ACCEPTED_FOR_PAGE_VIEW:
        return PageViewRefusal.NOT_EXACT
    return placement


def _fields_carried(locator: Locator) -> list[str]:
    """The names of the position fields a Locator carried, never their values."""
    return [
        *(f"locations.{name}" for name in locator.locations.to_dict()),
        *(f"text.{name}" for name in locator.text.to_dict()),
    ]
