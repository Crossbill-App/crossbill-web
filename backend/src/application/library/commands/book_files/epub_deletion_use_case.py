"""Use case for deleting a book's EPUB file."""

import logging

from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.domain.library.entities.book import Book

logger = logging.getLogger(__name__)


class EpubDeletionUseCase:
    """Deletes the EPUB file of a book."""

    def __init__(self, file_repository: FileRepositoryProtocol) -> None:
        """Initialize use case with dependencies."""
        self.file_repository = file_repository

    async def delete_epub(self, book: Book) -> bool:
        """Delete the book's EPUB and cover from storage; ``False`` if storage held no EPUB."""
        epub_deleted = await self.file_repository.delete_epub(book.epub_file)
        await self.file_repository.delete_cover(book.cover_file)
        if epub_deleted:
            logger.info(f"Deleted the EPUB of book {book.id.value}")
        else:
            logger.info(f"Storage held no EPUB for book {book.id.value}")
        return epub_deleted
