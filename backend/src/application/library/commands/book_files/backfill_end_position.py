"""Fill in the end position of a book stored before its EPUB was indexed."""

from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.domain.common.value_objects.position import Position
from src.domain.common.value_objects.position_index import PositionIndex
from src.domain.library.entities.book import Book


async def backfill_end_position(
    book: Book, index: PositionIndex, book_repository: BookRepositoryProtocol
) -> None:
    """Store the book's end position where it is missing."""
    if index.total_elements == 0 or book.end_position is not None:
        return
    book.update_end_position(Position(index=index.total_elements, char_index=0))
    await book_repository.save(book)
