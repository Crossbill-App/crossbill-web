"""The rows a book's Character Offsets are recomputed from and written to.

A chapter, session or position xpoint that does not parse arrives as ``None``, the same
as one that is absent. A highlight and a Page View always have both of their xpoints.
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
from src.domain.reading.value_objects.session_offsets import SessionOffsets


@dataclass(frozen=True)
class PageViewId(EntityId):
    """The row id of a stored Page View, which the domain holds only as a value."""

    value: int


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
    sessions: dict[ReadingSessionId, XPointRange | None]
    positions: dict[WebReadingPositionId, XPoint | None]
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
    deleted instead. A chapter the book cannot place is absent from ``chapters`` and
    keeps the offsets it has.
    """

    length: CharacterOffset
    chapters: dict[ChapterId, CharacterRange]
    highlights: dict[HighlightId, PlacedHighlight]
    sessions: dict[ReadingSessionId, SessionOffsets | None]
    positions: dict[WebReadingPositionId, CharacterOffset | None]
    page_views: dict[PageViewId, CharacterRange]
    unplaced_highlights: list[HighlightId]
    unplaced_page_views: list[PageViewId]


class BookOffsetsStoreProtocol(Protocol):
    async def books_not_counted_by(self, rule_version: int) -> list[BookFile]:
        """Every book with an EPUB whose offsets another rule, or no rule, last recomputed.

        A book still waiting for its EPUB has no offsets to recompute.
        """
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
