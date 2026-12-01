"""The rows a stored-offsets migration reads xpoints from and writes Character Offsets to.

A stored xpoint that does not parse arrives as ``None``, the same as one that is absent.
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
    ebook_file: str | None


@dataclass(frozen=True)
class BookXPoints:
    """Every row of one book that is placed by an xpoint, whether or not it has one."""

    chapters: dict[ChapterId, XPoint | None]
    highlights: dict[HighlightId, XPointRange | None]
    sessions: dict[ReadingSessionId, XPointRange | None]
    positions: dict[WebReadingPositionId, XPoint | None]
    page_views: dict[PageViewId, XPointRange | None]


@dataclass(frozen=True)
class BookOffsetsUpdate:
    """The offsets to store for one book's rows, ``None`` storing ``NULL``."""

    length: CharacterOffset
    chapters: dict[ChapterId, CharacterOffset | None]
    highlights: dict[HighlightId, CharacterRange | None]
    sessions: dict[ReadingSessionId, SessionOffsets | None]
    positions: dict[WebReadingPositionId, CharacterOffset | None]
    page_views: dict[PageViewId, CharacterRange]


class StoredOffsetsStoreProtocol(Protocol):
    """Reads and writes inside the caller's transaction, and never commits or rolls back."""

    async def list_books(self) -> list[BookFile]:
        """Every book of every user."""
        ...

    async def xpoints_of(self, book_id: BookId) -> BookXPoints: ...

    async def write_offsets(self, book_id: BookId, offsets: BookOffsetsUpdate) -> None: ...

    async def delete_page_views(self, page_view_ids: list[PageViewId]) -> None: ...
