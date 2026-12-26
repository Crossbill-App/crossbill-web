"""Protocol for Chapter repository in library context."""

from typing import Protocol

from src.domain.common.value_objects.ids import BookId, ChapterId, UserId
from src.domain.library.entities.chapter import Chapter, TocChapter


class ChapterRepositoryProtocol(Protocol):
    """Protocol for Chapter repository operations in library context."""

    async def find_by_id(self, chapter_id: ChapterId, user_id: UserId) -> Chapter | None:
        """Find a chapter by ID with ownership verification."""
        ...

    async def find_by_ids(self, chapter_ids: list[int], user_id: UserId) -> list[Chapter]:
        """Find chapters by ids with ownership verification."""
        ...

    async def find_all_by_book(self, book_id: BookId, user_id: UserId) -> list[Chapter]:
        """Find all chapters for a book, ordered by chapter_number."""
        ...

    async def add_chapters(self, book_id: BookId, chapters: list[TocChapter]) -> None:
        """Insert a book's table of contents in order, all chapters or none."""
        ...

    async def save_star(self, chapter: Chapter) -> None:
        """Store whether, and since when, the chapter is starred."""
        ...
