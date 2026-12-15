"""A book's stored EPUB, fetched and opened."""

import asyncio
from typing import Protocol

from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsOpener,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol


class BookWithEpubFile(Protocol):
    @property
    def epub_file(self) -> str: ...


async def read_stored_epub[B: BookLocations](
    book: BookWithEpubFile,
    file_repository: FileRepositoryProtocol,
    book_locations_service: BookLocationsOpener[B],
) -> B:
    """Fetch and open the book's EPUB.

    Raises:
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
    """
    content = await file_repository.get_epub(book.epub_file)
    # Off the event loop: opening parses every spine document of the book.
    return await asyncio.to_thread(book_locations_service.open, content)
