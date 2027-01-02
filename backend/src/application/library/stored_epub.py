"""A book's stored EPUB, fetched and opened."""

import asyncio
from dataclasses import dataclass
from typing import Protocol

from src.application.library.protocols.book_opener import (
    BookOpener,
    OpenedBook,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.domain.common.value_objects import BookId, UserId


class BookWithEpubFile(Protocol):
    @property
    def epub_file(self) -> str: ...


@dataclass(frozen=True)
class BookFile:
    id: BookId
    user_id: UserId
    epub_file: str


async def read_stored_epub[B: OpenedBook](
    book: BookWithEpubFile,
    file_repository: FileRepositoryProtocol,
    book_opener: BookOpener[B],
) -> B:
    """Fetch and open the book's EPUB.

    Raises:
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
    """
    content = await file_repository.get_epub(book.epub_file)
    # Off the event loop: opening parses every spine document of the book.
    return await asyncio.to_thread(book_opener.open, content)
