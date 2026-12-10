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
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.reading_place import ReadingPlace


class Refusal(StrEnum):
    """Why a session is not stored. Each is permanent: no later send changes it."""

    END_BEFORE_START = "end_before_start"
    TOO_SHORT = "too_short"
    NO_PAGE_VIEW = "no_page_view"


@dataclass(frozen=True)
class StoredPageViews:
    """What the store holds of a Reading Session's Page Views, which are never loaded."""

    count: int = 0
    reading_time: timedelta = timedelta()


@dataclass
class ReadingSession(AggregateRoot[ReadingSessionId]):
    """
    Reading session aggregate root.

    Represents one sitting of reading: its Page Views and where the reader stopped.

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

    stopped_at: ReadingPlace
    device_id: str

    content_hash: ContentHash = field(init=False)

    created_at: datetime | None = None

    # Only the Page Views recorded since loading; the stored ones are never loaded
    _new_page_views: list[PageView] = field(default_factory=list, repr=False)

    # ``None`` when the session was loaded without them, which leaves it unable to
    # say whether it is worth keeping.
    stored_page_views: StoredPageViews | None = None

    def __post_init__(self) -> None:
        """Validate invariants."""
        # Read as instants, because a session extended in place carries an end time from
        # the server's clock beside a start time the store handed back without a zone.
        if as_aware(self.end_time) < as_aware(self.start_time):
            raise DomainError("End time must be after start time")

        hash_input = f"{self.book_id}|{self.user_id}|{self.start_time}|{self.device_id}"
        self.content_hash = ContentHash.compute(hash_input)

    @classmethod
    def create(
        cls,
        user_id: UserId,
        book_id: BookId,
        start_time: datetime,
        end_time: datetime,
        stopped_at: ReadingPlace,
        device_id: str,
    ) -> "ReadingSession":
        """
        Factory method for creating a new reading session.

        Args:
            user_id: User who read
            book_id: Book that was read
            start_time: Session start time
            end_time: Session end time
            stopped_at: Where the reader stopped
            device_id: The device that recorded the session

        Returns:
            New ReadingSession instance
        """

        return cls(
            id=ReadingSessionId.generate(),
            user_id=user_id,
            book_id=book_id,
            start_time=start_time,
            end_time=end_time,
            stopped_at=stopped_at,
            device_id=device_id,
            stored_page_views=StoredPageViews(),
        )

    def extend_to(self, moment: datetime, place: ReadingPlace | None = None) -> None:
        """Carry an ongoing session forward to ``moment``, stopped at ``place`` if given.

        The end time only ever moves forward: a write that overtook another can
        offer an earlier moment, and taking it would shorten a session that really
        did run that long. Where the reader stopped follows them backwards as well as
        forwards.
        """
        if as_aware(moment) < as_aware(self.start_time):
            raise DomainError("A reading session cannot be extended to before it started")

        self.end_time = max(as_aware(self.end_time), as_aware(moment))

        if place is not None:
            self.stopped_at = place

    def refusal(self, minimum_reading_time: timedelta) -> Refusal | None:
        """Why the session is not worth keeping, or ``None`` when it is.

        A session is kept by its Reading Time, counting the Page Views the store
        holds with those recorded since loading. One without a Page View has no
        time, and is refused for that alone.
        """
        if self.stored_page_views is None:
            raise ValueError("A session loaded without its stored Page Views cannot be judged")
        if not self.stored_page_views.count and not self._new_page_views:
            return Refusal.NO_PAGE_VIEW
        if self.stored_page_views.reading_time + self._new_reading_time() < minimum_reading_time:
            return Refusal.TOO_SHORT
        return None

    @property
    def new_page_views(self) -> list[PageView]:
        """The Page Views recorded since the session was loaded, for the repository to insert."""
        return list(self._new_page_views)

    def record_page_views(self, page_views: Sequence[PageView]) -> None:
        self._new_page_views.extend(page_views)

    def page_views_stored(self) -> None:
        """Count the Page Views recorded since loading as stored, once the store has them."""
        if self.stored_page_views is not None:
            self.stored_page_views = StoredPageViews(
                count=self.stored_page_views.count + len(self._new_page_views),
                reading_time=self.stored_page_views.reading_time + self._new_reading_time(),
            )
        self._new_page_views = []

    def _new_reading_time(self) -> timedelta:
        return sum((page_view.duration for page_view in self._new_page_views), timedelta())
