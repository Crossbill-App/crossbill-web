"""A book's stored EPUB, read back to place what is written against it."""

import asyncio
from typing import Protocol

from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol


class BookWithEpubFile(Protocol):
    @property
    def ebook_file(self) -> str: ...


async def read_stored_epub(
    book: BookWithEpubFile,
    file_repository: FileRepositoryProtocol,
    book_locations_service: BookLocationsServiceProtocol,
) -> BookLocations:
    """Fetch and open the book's EPUB.

    Raises:
        StoredEpubMissingError: If storage has lost the EPUB.
        UnreadableEpubError: If the EPUB's text cannot be read.
    """
    content = await file_repository.get_epub(book.ebook_file)
    # Off the event loop: opening parses every document of the book.
    return await asyncio.to_thread(book_locations_service.open, content)
