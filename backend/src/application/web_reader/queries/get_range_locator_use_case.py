"""Read use case for where a range of a book's text is, as a Readium Locator."""

import asyncio
from dataclasses import dataclass
from enum import StrEnum

from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.web_reader.locators import Locator
from src.application.web_reader.protocols.readium_book_opener import (
    ReadiumBookOpener,
    ReadiumOpenedBook,
)
from src.domain.common.value_objects import XPointRange
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.exceptions import BookNotFoundError
from src.domain.web_reader.exceptions import RangeNotInBookError


class LocatorExtent(StrEnum):
    """How much of the range asked for a Locator covers."""

    RANGE = "range"
    START = "start"


@dataclass(frozen=True)
class RangeLocator:
    """The Locator of a range, or of its start where the range has no single Locator."""

    locator: Locator
    extent: LocatorExtent


class GetRangeLocatorUseCase:
    """Answer where a range of one book's text is."""

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        file_repository: FileRepositoryProtocol,
        book_opener: ReadiumBookOpener,
    ) -> None:
        self.book_repository = book_repository
        self.file_repository = file_repository
        self.book_opener = book_opener

    async def get_range_locator(
        self, book_id: BookId, user_id: UserId, xpoints: XPointRange
    ) -> RangeLocator:
        """Return where the range is.

        Raises:
            BookNotFoundError: If the user has no such book.
            RangeNotInBookError: If the range's start names no place in the book.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        book = await self.book_repository.find_by_id(book_id, user_id)
        if book is None:
            raise BookNotFoundError(book_id.value)
        opened_book = await read_stored_epub(book, self.file_repository, self.book_opener)
        range_locator = await asyncio.to_thread(_range_locator_in, opened_book, xpoints)
        if range_locator is None:
            raise RangeNotInBookError(xpoints)
        return range_locator


def _range_locator_in(opened_book: ReadiumOpenedBook, xpoints: XPointRange) -> RangeLocator | None:
    if locator := opened_book.locator_of(xpoints):
        return RangeLocator(locator, LocatorExtent.RANGE)
    if start := opened_book.caret_locator_of(xpoints.start):
        return RangeLocator(start, LocatorExtent.START)
    return None
