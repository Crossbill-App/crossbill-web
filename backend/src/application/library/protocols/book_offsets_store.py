"""The rows a book's Character Offsets are recomputed from and written to.

A chapter or session xpoint that is absent arrives as ``None``. A highlight, a Page
View and a position always have their xpoints.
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
    WebReadingPositionId,
    XPoint,
    XPointRange,
)


@dataclass(frozen=True)
class PageViewId(EntityId):
    """The row id of a stored Page View, which the domain holds only as a value."""

    value: int


@dataclass(frozen=True)
class SessionEnds[T]:
    """Where a session began and where it stopped, either of which it can lack."""

    start: T | None
    end: T | None


@dataclass(frozen=True)
class BookFile:
    id: BookId
    user_id: UserId
    ebook_file: str


@dataclass(frozen=True)
class BookXPoints:
    """Every row of one book that is placed by an xpoint, whether or not it has one."""

    chapters_in_toc_order: list[tuple[ChapterId, XPoint | None]]
    highlights: dict[HighlightId, XPointRange]
    sessions: dict[ReadingSessionId, SessionEnds[XPoint]]
    positions: dict[WebReadingPositionId, XPoint]
    page_views: dict[PageViewId, XPointRange]


@dataclass(frozen=True)
class PlacedHighlight:
    """Where a highlight lies in its book, and the chapter holding its start, if any."""

    offsets: CharacterRange
    chapter_id: ChapterId | None


@dataclass(frozen=True)
class BookOffsetsUpdate:
    """The offsets to store for one book's rows, and the chapter of each highlight,
    ``None`` storing ``NULL``.

    A highlight or Page View the book cannot place has no offsets to store, and is
    deleted instead. A chapter or position the book cannot place is absent from
    ``chapters`` or ``positions`` and keeps the offsets it has.
    """

    length: CharacterOffset
    chapters: dict[ChapterId, CharacterRange]
    highlights: dict[HighlightId, PlacedHighlight]
    sessions: dict[ReadingSessionId, SessionEnds[CharacterOffset]]
    positions: dict[WebReadingPositionId, CharacterOffset]
    page_views: dict[PageViewId, CharacterRange]
    unplaced_highlights: list[HighlightId]
    unplaced_page_views: list[PageViewId]


class BookOffsetsStoreProtocol(Protocol):
    async def books_not_counted_by(self, rule_version: int) -> list[BookFile]:
        """Every book whose offsets another rule, or no rule, last recomputed."""
        ...

    async def xpoints_of(self, book_id: BookId) -> BookXPoints: ...

    async def save(self, book_id: BookId, offsets: BookOffsetsUpdate) -> None:
        """Write the offsets and each highlight's chapter and delete the unplaced rows,
        in one commit.

        Leaves every row's ``updated_at`` alone: a recomputation is not an edit.
        """
        ...

    async def mark_counted_by(self, book_id: BookId, rule_version: int) -> None:
        """Record that the rule has recomputed everything derived from the book's EPUB."""
        ...
