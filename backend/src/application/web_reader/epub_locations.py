"""Opening the EPUB of a book read in the browser, and placing what the reader sends in it."""

import asyncio
from dataclasses import dataclass
from datetime import datetime

import structlog

from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import BookWithEpubFile, read_stored_epub
from src.application.reading.services.page_view_placement import PageViewDrop, PageViewPlace
from src.application.web_reader.locators import (
    Locator,
    LocatorNotFoundError,
    Placement,
    PlacementConfidence,
)
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocations,
    ReadiumBookLocationsServiceProtocol,
)
from src.domain.common.value_objects import BookId, CharacterRange, XPointRange
from src.domain.library.exceptions import UnreadableEpubError
from src.domain.web_reader.exceptions import BookFileUnreadableError, UnresolvablePositionError

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class LocatorPageView:
    """A screen the Web Reader reports: quotes of its first and last words."""

    start: Locator
    end: Locator
    shown_at: datetime
    duration_ms: int


async def read_epub_locations(
    book: BookWithEpubFile,
    file_repository: FileRepositoryProtocol,
    book_locations_service: ReadiumBookLocationsServiceProtocol,
) -> ReadiumBookLocations:
    """Fetch and open the book's EPUB.

    Raises:
        BookFileUnreadableError: If the EPUB's text cannot be read.
    """
    try:
        return await read_stored_epub(book, file_repository, book_locations_service)
    except UnreadableEpubError as exc:
        raise BookFileUnreadableError(exc.reason) from exc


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
            "unplaceable_locator",
            book_id=book_id.value,
            href=locator.href,
            fields=_fields_carried(locator),
            # The cause's type, not its message: the message quotes the book.
            reason=type(exc.__cause__).__name__,
        )
        raise UnresolvablePositionError(str(exc)) from exc
    if placement.confidence not in accepted:
        logger.info(
            "rejected_weak_placement",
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
) -> PageViewPlace | PageViewDrop:
    """Where the book holds a Page View's first and last words, placed exactly."""
    first_words = _exactly_placed(book_locations, report.start)
    if isinstance(first_words, PageViewDrop):
        return first_words
    last_words = _exactly_placed(book_locations, report.end)
    if isinstance(last_words, PageViewDrop):
        return last_words
    return PageViewPlace(
        XPointRange(first_words.xpoints.start, last_words.xpoints.end),
        CharacterRange(first_words.offsets.start, last_words.offsets.end),
    )


def _exactly_placed(
    book_locations: ReadiumBookLocations, locator: Locator
) -> Placement | PageViewDrop:
    """A Page View is counted in characters, so a progression's approximate place will
    not do, nor a quote that may name words on another page."""
    try:
        placement = book_locations.place(locator)
    except LocatorNotFoundError:
        return PageViewDrop.NOT_IN_BOOK
    if placement.confidence is not PlacementConfidence.EXACT:
        return PageViewDrop.NOT_EXACT
    return placement


def _fields_carried(locator: Locator) -> list[str]:
    """The names of the position fields a Locator carried, never their values."""
    return [
        *(f"locations.{name}" for name in locator.locations.to_dict()),
        *(f"text.{name}" for name in locator.text.to_dict()),
    ]
