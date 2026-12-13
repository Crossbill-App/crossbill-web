"""Port for the Web Reader's questions of a book's EPUB: placing Readium Locators in
the book, and deriving Locators from xpoints."""

from typing import Protocol

from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsOpener,
)
from src.application.web_reader.locators import Locator, LocatorPlacement
from src.domain.common.value_objects import XPoint, XPointRange


class ReadiumBookLocations(BookLocations, Protocol):
    """One opened book that also speaks Readium Locators."""

    def locator_of(self, xpoints: XPointRange) -> Locator | None:
        """The Locator quoting the range, or ``None`` when the range has no single
        Locator: it names no place in this book, or its ends lie in two documents and
        a Locator addresses one."""
        ...

    def caret_locator_of(self, xpoint: XPoint) -> Locator | None:
        """The Locator of the place with no extent the xpoint names, its quote empty, or
        ``None`` when the xpoint names no place in this book."""
        ...

    def place(self, locator: Locator) -> LocatorPlacement:
        """Where a Locator lands: found by its quote, or by its progression when it has
        no text. ``cssSelector`` and ``fragments`` are ignored.

        Graded, not filtered: a caller checks ``confidence`` against a floor of its own.

        Raises:
            LocatorNotFoundError: If this book does not hold the place the Locator
                names, or the place holds no text an xpoint can name.
        """
        ...


class ReadiumBookLocationsServiceProtocol(BookLocationsOpener[ReadiumBookLocations], Protocol):
    """Opens a book's EPUB for the Web Reader."""
