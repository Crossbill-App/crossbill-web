"""The stored EPUB a KOReader sync places what it writes in."""

import asyncio
from dataclasses import dataclass

from src.application.library.protocols.book_offsets_service import (
    BookOffsets,
    BookOffsetsServiceProtocol,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.protocols.position_index_service import PositionIndexServiceProtocol
from src.domain.common.value_objects.position_index import PositionIndex
from src.domain.library.entities.book import Book
from src.domain.library.exceptions import EbookFileNotFoundError


@dataclass(frozen=True)
class StoredEpub:
    content: bytes
    position_index: PositionIndex
    offsets: BookOffsets


async def read_stored_epub(
    book: Book,
    file_repository: FileRepositoryProtocol,
    position_index_service: PositionIndexServiceProtocol,
    book_offsets_service: BookOffsetsServiceProtocol,
) -> StoredEpub:
    """Read and open the book's EPUB.

    Raises:
        EbookFileNotFoundError: If the book has no stored EPUB.
        UnreadableEpubError: If the EPUB's text cannot be read.
    """
    content = await file_repository.get_epub(book.ebook_file)
    if not content:
        raise EbookFileNotFoundError(book.id.value)
    offsets = await asyncio.to_thread(book_offsets_service.open, content)
    return StoredEpub(content, position_index_service.build_position_index(content), offsets)
