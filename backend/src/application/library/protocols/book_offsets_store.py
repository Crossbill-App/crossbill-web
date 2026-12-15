"""The rows a book's Character Offsets are recomputed from and written to.

A chapter xpoint that is absent arrives as ``None``. A highlight, a Reading Session and a
Page View always have their xpoints.
"""

from dataclasses import dataclass
from typing import Protocol

from src.domain.common.entity import EntityId
from src.domain.common.value_objects import (
    BookId,
    ChapterId,
    CharacterOffset,
    CharacterRange,
    HighlightId,
    ReadingSessionId,
    UserId,
    XPoint,
    XPointRange,
)


@dataclass(frozen=True)
class PageViewId(EntityId):
    """The row id of a stored Page View, which the domain holds only as a value."""

    value: int


@dataclass(frozen=True)
class BookFile:
    id: BookId
    user_id: UserId
    epub_file: str


@dataclass(frozen=True)
class BookXPoints:
    """Every row of one book that is placed by an xpoint, whether or not it has one."""

    chapters_in_toc_order: list[tuple[ChapterId, XPoint | None]]
    highlights: dict[HighlightId, XPointRange]
    reading_sessions: dict[ReadingSessionId, XPoint]
    page_views: dict[PageViewId, XPointRange]


@dataclass(frozen=True)
class HighlightOffsets:
    """A highlight's Character Offsets, and the chapter holding its start, if any."""

    offsets: CharacterRange
    chapter_id: ChapterId | None


@dataclass(frozen=True)
class BookOffsetsUpdate:
    """The offsets to store for one book's rows, and the chapter of each highlight,
    ``None`` storing ``NULL``.

    A highlight or Page View the book cannot place has no offsets to store, and is
    deleted instead. A chapter or Reading Session the book cannot place is absent from
    ``chapters`` or ``reading_sessions`` and keeps the offsets it has.
    """

    total_characters: CharacterOffset
    chapters: dict[ChapterId, CharacterRange]
    highlights: dict[HighlightId, HighlightOffsets]
    reading_sessions: dict[ReadingSessionId, CharacterOffset]
    page_views: dict[PageViewId, CharacterRange]
    unplaced_highlights: list[HighlightId]
    unplaced_page_views: list[PageViewId]


class BookOffsetsStoreProtocol(Protocol):
    """Writes inside a transaction the calling use case commits; no method commits."""

    async def books_not_counted_by(self, offsets_version: int) -> list[BookFile]:
        """Every book whose offsets another rule, or no rule, last recomputed."""
        ...

    async def xpoints_of(self, book_id: BookId) -> BookXPoints: ...

    async def save(self, book_id: BookId, offsets: BookOffsetsUpdate) -> None:
        """Write the offsets and each highlight's chapter and delete the unplaced rows.

        Leaves every row's ``updated_at`` alone: a recomputation is not an edit.
        """
        ...

    async def mark_counted_by(self, book_id: BookId, offsets_version: int) -> None:
        """Record that the rule has recomputed everything derived from the book's EPUB."""
        ...
