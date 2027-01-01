"""Read model for the two book-list views.

These are view DTOs, not domain entities: they exist to be rendered and must
never be fed back into a command. See ``docs/adr/0001-read-models-and-query-services.md``.

The library list and the recent-books list render the same response schema,
so they share one DTO and one port with a method each.
"""

from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from src.domain.common.value_objects.ids import UserId
from src.domain.library.entities.book import ReadingStage


class BookSort(StrEnum):
    """What the library list can be ordered by."""

    TITLE = "title"
    AUTHOR = "author"
    DATE_ADDED = "date_added"
    RECENT_ACTIVITY = "recent_activity"


class SortOrder(StrEnum):
    """Which end of a sort comes first."""

    ASC = "asc"
    DESC = "desc"


@dataclass(frozen=True)
class BookListCriteria:
    """Which books the library list keeps, and in what order.

    ``reading_stages`` keeps the books at any of the given stages, where
    ``None`` stands for a book with no stage set; empty keeps every book.
    A book without the value it is sorted by comes last in either order.
    """

    include_only_with_flashcards: bool = False
    search_text: str | None = None
    reading_stages: Collection[ReadingStage | None] = ()
    sort: BookSort = BookSort.TITLE
    order: SortOrder = SortOrder.ASC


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
    rating: float | None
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
        criteria: BookListCriteria,
    ) -> PaginatedBookList:
        """Return a page of the user's books that meet the criteria, plus the total."""
        ...

    async def list_ids(self, user_id: UserId) -> frozenset[int]:
        """Return the ids of all the user's books."""
        ...

    async def list_recent(self, user_id: UserId, limit: int) -> tuple[BookWithCountsView, ...]:
        """Return the books last opened or synced, most recent of the two first."""
        ...
