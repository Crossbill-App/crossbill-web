"""Read model for a book's Reading Session list.

These are view DTOs, not domain entities: they exist to be rendered and must
never be fed back into a command. See ``docs/adr/0001-read-models-and-query-services.md``.
"""

from dataclasses import dataclass
from datetime import datetime as dt
from datetime import timedelta
from typing import Protocol

from src.application.common.queries.highlight_row import HighlightLabelView
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.services.read_text import StandardPageRange


@dataclass(frozen=True)
class ReadingSessionHighlightView:
    """A highlight recorded during a Reading Session.

    Deliberately thinner than the book-details highlight: this list has never
    carried a Reading Session highlight's chapter, tags or flashcards.
    """

    id: int
    book_id: int
    chapter_id: int | None
    text: str
    datetime: dt
    label: HighlightLabelView | None
    withheld: bool
    starred: bool
    created_at: dt
    updated_at: dt


@dataclass(frozen=True)
class ReadingSessionView:
    """One Reading Session as the list renders it."""

    id: int
    book_id: int
    device_id: str
    content_hash: str
    start_time: dt
    end_time: dt
    reading_time: timedelta
    pages_read: int
    standard_page_ranges: tuple[StandardPageRange, ...]
    created_at: dt
    highlights: tuple[ReadingSessionHighlightView, ...]


@dataclass(frozen=True)
class PaginatedReadingSessions:
    """One page of a book's Reading Sessions, plus the unpaginated total."""

    reading_sessions: tuple[ReadingSessionView, ...]
    total: int


class ReadingSessionQueryProtocol(Protocol):
    """Port for reading a book's Reading Session list."""

    async def list_for_book(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> PaginatedReadingSessions | None:
        """Return a page of Reading Sessions newest first, or ``None`` for a book the user lacks."""
        ...
