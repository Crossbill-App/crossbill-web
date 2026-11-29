"""Reads a chapter's own text out of its book's EPUB."""

import structlog

from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.reading.protocols.ebook_text_extraction_service import (
    EbookTextExtractionServiceProtocol,
)
from src.domain.common.exceptions import DomainError, ValidationError
from src.domain.common.value_objects.ids import UserId
from src.domain.library.entities.chapter import Chapter
from src.domain.reading.exceptions import BookNotFoundError

logger = structlog.get_logger(__name__)


class ChapterTextReader:
    def __init__(
        self,
        book_repo: BookRepositoryProtocol,
        file_repo: FileRepositoryProtocol,
        text_extraction_service: EbookTextExtractionServiceProtocol,
    ) -> None:
        self.book_repo = book_repo
        self.file_repo = file_repo
        self.text_extraction = text_extraction_service

    async def read(self, chapter: Chapter, user_id: UserId) -> str:
        if not chapter.start_xpoint:
            raise ValidationError(
                "Chapter does not have position data. EPUB must be uploaded with chapter positions."
            )

        book = await self.book_repo.find_by_id(chapter.book_id, user_id)
        if not book or not book.ebook_file or book.file_type != "epub":
            raise BookNotFoundError(chapter.book_id.value)
        epub_content = await self.file_repo.get_epub(book.ebook_file)
        if not epub_content:
            raise BookNotFoundError(chapter.book_id.value)

        try:
            return self.text_extraction.extract_chapter_text(
                epub_content=epub_content,
                start_xpoint=chapter.start_xpoint,
                end_xpoint=chapter.end_xpoint,
            )
        except Exception as e:
            logger.error(
                "failed_to_extract_chapter_text", chapter_id=chapter.id.value, error=str(e)
            )
            raise DomainError(f"Failed to extract chapter content: {e}") from e
