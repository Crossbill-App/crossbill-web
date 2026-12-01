"""Opening the EPUB of a book read in the browser to count Character Offsets in."""

from src.application.library.protocols.book_offsets_service import (
    BookOffsets,
    BookOffsetsServiceProtocol,
)
from src.application.library.stored_epub import open_book_offsets
from src.domain.library.exceptions import UnreadableEpubError
from src.domain.web_reader.exceptions import BookFileUnreadableError


async def open_epub_offsets(
    book_offsets_service: BookOffsetsServiceProtocol, content: bytes
) -> BookOffsets:
    """Raises BookFileUnreadableError: If the EPUB's text cannot be read."""
    try:
        return await open_book_offsets(book_offsets_service, content)
    except UnreadableEpubError as exc:
        raise BookFileUnreadableError(exc.reason) from exc
