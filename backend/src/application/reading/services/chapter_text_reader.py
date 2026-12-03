"""Reads a chapter's own text out of its book's EPUB."""

import asyncio
from dataclasses import dataclass

from src.application.library.protocols.book_locations_service import (
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.domain.common.exceptions import ValidationError
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.library.entities.chapter import Chapter
from src.domain.reading.exceptions import BookNotFoundError, ChapterNotFoundError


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
        book_locations_service: BookLocationsServiceProtocol,
    ) -> None:
        self.chapter_repo = chapter_repo
        self.book_repo = book_repo
        self.file_repo = file_repo
        self.book_locations_service = book_locations_service

    async def read(self, chapter_id: ChapterId, user_id: UserId) -> ChapterText:
        """The chapter and the text between its Character Offsets.

        Raises:
            ChapterNotFoundError: If the user has no such chapter.
            ValidationError: If the chapter has no Character Offsets.
            BookNotFoundError: If the user has no such book.
            EbookFileNotFoundError: If the book has no stored EPUB.
            UnreadableEpubError: If the stored EPUB's text cannot be read.
        """
        chapter = await self.chapter_repo.find_by_id(chapter_id, user_id)
        if not chapter:
            raise ChapterNotFoundError(chapter_id.value)
        return ChapterText(chapter=chapter, text=await self._text(chapter, user_id))

    async def _text(self, chapter: Chapter, user_id: UserId) -> str:
        if chapter.offsets is None:
            raise ValidationError("Chapter has no position in its book's EPUB.")

        book = await self.book_repo.find_by_id(chapter.book_id, user_id)
        if not book:
            raise BookNotFoundError(chapter.book_id.value)
        book_locations = await read_stored_epub(book, self.file_repo, self.book_locations_service)
        return await asyncio.to_thread(book_locations.text_of, chapter.offsets)
