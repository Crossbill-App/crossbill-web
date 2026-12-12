"""Read model for where a book's highlights are in its EPUB, as Readium Locators.

The highlights themselves belong to ``reading``; what this view answers is the
web reader's own question -- where in the EPUB do I draw this. No Locator is
stored: each is derived from the highlight's xpoints against the book's EPUB.
"""

from dataclasses import dataclass
from typing import Protocol

from src.application.common.threads import each_in_thread
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.web_reader.locators import Locator
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocationsServiceProtocol,
)
from src.domain.common.value_objects import XPointRange
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId


@dataclass(frozen=True)
class HighlightLocatorView:
    """Where one highlight is in the EPUB; ``locator`` is ``None`` when the highlight's
    range has no single locator.

    The locator is in *container* coordinates -- a router points its href at
    the serving URL.
    """

    highlight_id: int
    locator: Locator | None


@dataclass(frozen=True)
class HighlightXPoints:
    """Live highlights' xpoints in id order, and the EPUB file they lie in."""

    ebook_file: str
    by_highlight: dict[HighlightId, XPointRange]


class HighlightLocatorQueryProtocol(Protocol):
    """Port reading the xpoints of a book's highlights."""

    async def xpoints_for_book(self, book_id: BookId, user_id: UserId) -> HighlightXPoints | None:
        """Return the book's live highlights, or ``None`` if no such book."""
        ...

    async def xpoints_for_highlight(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightXPoints | None:
        """Return the one highlight, or ``None`` if the user has no live one."""
        ...


class HighlightLocators:
    """Derives highlights' Locators from one read of their book's EPUB."""

    def __init__(
        self,
        file_repository: FileRepositoryProtocol,
        book_locations_service: ReadiumBookLocationsServiceProtocol,
    ) -> None:
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service

    async def derive(self, highlights: HighlightXPoints) -> list[HighlightLocatorView]:
        """One view per highlight, in the order given.

        Raises:
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        if not highlights.by_highlight:
            return []
        book_locations = await read_stored_epub(
            highlights, self.file_repository, self.book_locations_service
        )
        locators = await each_in_thread(highlights.by_highlight, book_locations.locator_of)
        return [
            HighlightLocatorView(highlight_id=highlight_id.value, locator=locator)
            for highlight_id, locator in locators.items()
        ]
