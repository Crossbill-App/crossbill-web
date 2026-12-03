"""Opening the EPUB of a book read in the browser, and placing what the reader sends in it."""

import asyncio

import structlog

from src.application.library.locations import (
    Locator,
    LocatorNotFoundError,
    Placement,
    PlacementConfidence,
)
from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import BookWithEpubFile, read_stored_epub
from src.domain.common.value_objects import BookId
from src.domain.library.exceptions import UnreadableEpubError
from src.domain.web_reader.exceptions import BookFileUnreadableError, UnresolvablePositionError

logger = structlog.get_logger(__name__)


async def read_epub_locations(
    book: BookWithEpubFile,
    file_repository: FileRepositoryProtocol,
    book_locations_service: BookLocationsServiceProtocol,
) -> BookLocations:
    """Fetch and open the book's EPUB.

    Raises:
        EbookFileNotFoundError: If the book has no stored EPUB.
        BookFileUnreadableError: If the EPUB's text cannot be read.
    """
    try:
        return await read_stored_epub(book, file_repository, book_locations_service)
    except UnreadableEpubError as exc:
        raise BookFileUnreadableError(exc.reason) from exc


async def place_or_refuse(
    book_locations: BookLocations,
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


def _fields_carried(locator: Locator) -> list[str]:
    """The names of the position fields a Locator carried, never their values."""
    return [
        *(f"locations.{name}" for name in locator.locations.to_dict()),
        *(f"text.{name}" for name in locator.text.to_dict()),
    ]
