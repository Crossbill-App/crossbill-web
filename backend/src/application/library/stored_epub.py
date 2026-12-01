"""A book's stored EPUB, read back to place what is written against it."""

import asyncio
from dataclasses import dataclass
from typing import Protocol

from src.application.library.protocols.book_offsets_service import (
    BookOffsets,
    BookOffsetsServiceProtocol,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.domain.common.value_objects import BookId
from src.domain.library.exceptions import EbookFileNotFoundError


class BookWithEpubFile(Protocol):
    @property
    def id(self) -> BookId: ...

    @property
    def ebook_file(self) -> str | None: ...


@dataclass(frozen=True)
class StoredEpub:
    content: bytes
    offsets: BookOffsets


async def fetch_stored_epub(
    book: BookWithEpubFile, file_repository: FileRepositoryProtocol
) -> bytes:
    """The book's EPUB.

    Raises:
        EbookFileNotFoundError: If the book has no stored EPUB.
    """
    content = await file_repository.get_epub(book.ebook_file)
    if not content:
        raise EbookFileNotFoundError(book.id.value)
    return content


async def open_book_offsets(
    book_offsets_service: BookOffsetsServiceProtocol, content: bytes
) -> BookOffsets:
    """Open the EPUB off the event loop: it parses every document of the book.

    Raises:
        UnreadableEpubError: If the EPUB's text cannot be read.
    """
    return await asyncio.to_thread(book_offsets_service.open, content)


async def read_stored_epub(
    book: BookWithEpubFile,
    file_repository: FileRepositoryProtocol,
    book_offsets_service: BookOffsetsServiceProtocol,
) -> StoredEpub:
    """Fetch and open the book's EPUB.

    Raises:
        EbookFileNotFoundError: If the book has no stored EPUB.
        UnreadableEpubError: If the EPUB's text cannot be read.
    """
    content = await fetch_stored_epub(book, file_repository)
    return StoredEpub(content, await open_book_offsets(book_offsets_service, content))
