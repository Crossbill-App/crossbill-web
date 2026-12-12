"""
ReadingSession aggregate root.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from src.domain.common.aggregate_root import AggregateRoot
from src.domain.common.exceptions import DomainError
from src.domain.common.time import as_aware
from src.domain.common.value_objects import (
    BookId,
    ContentHash,
    ReadingSessionId,
    UserId,
)
from src.domain.reading.value_objects.caret import Caret
from src.domain.reading.value_objects.page_view import PageView


class ReadingSessionRefusal(StrEnum):
    """Why a Reading Session is not stored. Each is permanent: no later send changes it."""

    END_BEFORE_START = "end_before_start"
    TOO_SHORT = "too_short"
    NO_PAGE_VIEW = "no_page_view"


@dataclass
class ReadingSession(AggregateRoot[ReadingSessionId]):
    """
    Reading session aggregate root.

    Represents one continuous stretch of reading: its Page Views and its Stop.

    Business Rules:
    - Start time must be before end time
    - Reading Time is the sum of its Page Views' durations, not its span
    - Content hash prevents duplicate sessions
    """

    # Identity
    id: ReadingSessionId
    user_id: UserId
    book_id: BookId

    # Time tracking
    start_time: datetime
    end_time: datetime

    stop: Caret
    device_id: str

    content_hash: ContentHash

    created_at: datetime | None = None

    # Only the Page Views recorded since loading; the stored ones are never loaded
    _new_page_views: list[PageView] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        """Validate invariants."""
        if _ends_before_it_starts(self.start_time, self.end_time):
            raise DomainError("End time must be after start time")

    @classmethod
    def create(
        cls,
        user_id: UserId,
        book_id: BookId,
        start_time: datetime,
        end_time: datetime,
        device_id: str,
        page_views: Sequence[PageView],
    ) -> "ReadingSession | ReadingSessionRefusal":
        """A new session stopped where its last shown Page View starts, or why it is refused."""
        if not page_views:
            return ReadingSessionRefusal.NO_PAGE_VIEW
        if _ends_before_it_starts(start_time, end_time):
            return ReadingSessionRefusal.END_BEFORE_START
        return cls._new(
            user_id=user_id,
            book_id=book_id,
            start_time=start_time,
            end_time=end_time,
            device_id=device_id,
            page_views=page_views,
        )

    @classmethod
    def from_page_views(
        cls,
        user_id: UserId,
        book_id: BookId,
        device_id: str,
        page_views: Sequence[PageView],
    ) -> "ReadingSession":
        """A session that grows as its Page Views arrive: it starts when the first was
        shown and ends when the last ended.

        Raises:
            DomainError: If there is no Page View.
        """
        if not page_views:
            raise DomainError("A reading session has at least one Page View")
        return cls._new(
            user_id=user_id,
            book_id=book_id,
            start_time=min(page_view.shown_at for page_view in page_views),
            end_time=max(page_view.ended_at for page_view in page_views),
            device_id=device_id,
            page_views=page_views,
        )

    @classmethod
    def _new(
        cls,
        user_id: UserId,
        book_id: BookId,
        start_time: datetime,
        end_time: datetime,
        device_id: str,
        page_views: Sequence[PageView],
    ) -> "ReadingSession":
        session = cls(
            id=ReadingSessionId.generate(),
            user_id=user_id,
            book_id=book_id,
            start_time=start_time,
            end_time=end_time,
            stop=_start_of_last_shown(page_views),
            device_id=device_id,
            content_hash=ContentHash.compute(f"{book_id}|{user_id}|{start_time}|{device_id}"),
        )
        session._record_page_views(list(page_views))
        return session

    def add_page_views(self, page_views: Sequence[PageView]) -> None:
        """Grow the session by Page Views shown since it started.

        Its end moves to the latest end, never back, and it stops at the start of the
        one shown last among them.

        Raises:
            DomainError: If one was shown before the session started.
        """
        if not page_views:
            return
        if any(
            as_aware(page_view.shown_at) < as_aware(self.start_time) for page_view in page_views
        ):
            raise DomainError("A Page View cannot join a session that started after it")
        self.end_time = max(
            as_aware(self.end_time), *(as_aware(page_view.ended_at) for page_view in page_views)
        )
        self.stop = _start_of_last_shown(page_views)
        self._record_page_views(list(page_views))

    def refusal(self, minimum_reading_time: timedelta) -> ReadingSessionRefusal | None:
        """Why the session is not worth storing, or ``None`` when it is."""
        reading_time = sum((page_view.duration for page_view in self._new_page_views), timedelta())
        if reading_time < minimum_reading_time:
            return ReadingSessionRefusal.TOO_SHORT
        return None

    @property
    def new_page_views(self) -> list[PageView]:
        """The Page Views recorded since the session was loaded, for the store to insert."""
        return list(self._new_page_views)

    def _record_page_views(self, page_views: list[PageView]) -> None:
        self._new_page_views.extend(page_views)


def _ends_before_it_starts(start_time: datetime, end_time: datetime) -> bool:
    # Read as instants, so a time without a zone compares as the UTC every store records.
    return as_aware(end_time) < as_aware(start_time)


def _start_of_last_shown(page_views: Sequence[PageView]) -> Caret:
    """The last shown rather than the furthest in the book: a reader can stop behind
    where they began."""
    last = max(page_views, key=lambda page_view: page_view.shown_at)
    return Caret(last.xpoints.start, last.offsets.start)
