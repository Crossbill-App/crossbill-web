"""Read model for the two book-list views.

These are view DTOs, not domain entities: they exist to be rendered and must
never be fed back into a command. See ``docs/adr/0001-read-models-and-query-services.md``.

The library list and the recent-books list render the same response schema,
so they share one DTO and one port with a method each.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.domain.common.value_objects.ids import UserId
from src.domain.library.entities.book import ReadingStage


@dataclass(frozen=True)
class BookWithCountsView:
    """A book as the library lists render it, with its highlight, flashcard and note counts."""

    id: int
    ereader_book_id: str | None
    title: str
    authors: str | None
    isbn: str | None
    cover_file: str | None
    cover_blurhash: str | None
    description: str | None
    language: str | None
    page_count: int | None
    highlight_count: int
    flashcard_count: int
    note_count: int
    reading_stage: ReadingStage | None
    created_at: datetime
    updated_at: datetime
    last_viewed: datetime | None
    last_synced: datetime | None


@dataclass(frozen=True)
class PaginatedBookList:
    """One page of the library list, with the unpaginated total beside it."""

    books: tuple[BookWithCountsView, ...]
    total: int


class BookListQueryProtocol(Protocol):
    """Port for reading a user's books as a list."""

    async def list_books(
        self,
        user_id: UserId,
        offset: int,
        limit: int,
        include_only_with_flashcards: bool,
        search_text: str | None,
    ) -> PaginatedBookList:
        """Return a page of the user's books ordered by title, plus the total."""
        ...

    async def list_recent(self, user_id: UserId, limit: int) -> tuple[BookWithCountsView, ...]:
        """Return the books last opened or synced, most recent of the two first."""
        ...
