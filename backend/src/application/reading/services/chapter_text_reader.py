"""Reads a chapter's own text out of its book's EPUB."""

import asyncio
from dataclasses import dataclass

import structlog

from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.reading.protocols.ebook_text_extraction_service import (
    EbookTextExtractionServiceProtocol,
)
from src.domain.common.exceptions import DomainError, ValidationError
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.library.entities.chapter import Chapter
from src.domain.reading.exceptions import BookNotFoundError, ChapterNotFoundError

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ChapterText:
    chapter: Chapter
    text: str


class ChapterTextReader:
    def __init__(
        self,
        chapter_repo: ChapterRepositoryProtocol,
        book_repo: BookRepositoryProtocol,
        file_repo: FileRepositoryProtocol,
        text_extraction_service: EbookTextExtractionServiceProtocol,
    ) -> None:
        self.chapter_repo = chapter_repo
        self.book_repo = book_repo
        self.file_repo = file_repo
        self.text_extraction = text_extraction_service

    async def read(self, chapter_id: ChapterId, user_id: UserId) -> ChapterText:
        chapter = await self.chapter_repo.find_by_id(chapter_id, user_id)
        if not chapter:
            raise ChapterNotFoundError(chapter_id.value)
        return ChapterText(chapter=chapter, text=await self._text(chapter, user_id))

    async def _text(self, chapter: Chapter, user_id: UserId) -> str:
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
            return await asyncio.to_thread(
                self.text_extraction.extract_chapter_text,
                epub_content=epub_content,
                start_xpoint=chapter.start_xpoint,
                end_xpoint=chapter.end_xpoint,
            )
        except Exception as e:
            logger.error(
                "failed_to_extract_chapter_text", chapter_id=chapter.id.value, error=str(e)
            )
            raise DomainError(f"Failed to extract chapter content: {e}") from e
