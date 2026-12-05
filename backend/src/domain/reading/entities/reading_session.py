"""
ReadingSession aggregate root.
"""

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
from src.domain.reading.value_objects.session_offsets import ReadingPlace


class Refusal(StrEnum):
    """Why a session is not stored. Each is permanent: no later send changes it."""

    END_BEFORE_START = "end_before_start"
    TOO_SHORT = "too_short"
    NO_PAGE_VIEW = "no_page_view"


@dataclass
class ReadingSession(AggregateRoot[ReadingSessionId]):
    """
    Reading session aggregate root.

    Represents a continuous reading session recorded by an e-reader.

    Business Rules:
    - Start time must be before end time
    - Duration is computed from start/end times
    - Content hash prevents duplicate sessions
    """

    # Identity
    id: ReadingSessionId
    user_id: UserId
    book_id: BookId

    # Time tracking
    start_time: datetime
    end_time: datetime

    content_hash: ContentHash = field(init=False)

    # Only the Web Reader records where a session began.
    began_at: ReadingPlace | None = None
    stopped_at: ReadingPlace | None = None

    # Metadata
    device_id: str | None = None
    created_at: datetime | None = None

    # Related highlights (IDs only - don't load full entities)
    _highlight_ids: list[int] = field(default_factory=list, repr=False)

    # Only the Page Views recorded since loading; the stored ones are never loaded
    _new_page_views: list[PageView] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        """Validate invariants."""
        # Read as instants, because a session extended in place carries an end time from
        # the server's clock beside a start time the store handed back without a zone.
        if as_aware(self.end_time) < as_aware(self.start_time):
            raise DomainError("End time must be after start time")

        hash_input = f"{self.book_id}|{self.user_id}|{self.start_time}|{self.device_id or ''}"
        self.content_hash = ContentHash.compute(hash_input)

    @classmethod
    def create(
        cls,
        user_id: UserId,
        book_id: BookId,
        start_time: datetime,
        end_time: datetime,
        began_at: ReadingPlace | None = None,
        stopped_at: ReadingPlace | None = None,
        device_id: str | None = None,
    ) -> "ReadingSession":
        """
        Factory method for creating a new reading session.

        Args:
            user_id: User who read
            book_id: Book that was read
            start_time: Session start time
            end_time: Session end time
            began_at: Where the reader began, which only the Web Reader records
            stopped_at: Where the reader stopped
            device_id: Optional device identifier

        Returns:
            New ReadingSession instance
        """

        return cls(
            id=ReadingSessionId.generate(),
            user_id=user_id,
            book_id=book_id,
            start_time=start_time,
            end_time=end_time,
            began_at=began_at,
            stopped_at=stopped_at,
            device_id=device_id,
            _highlight_ids=[],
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

    def lasted(self, minimum_duration: timedelta) -> bool:
        return as_aware(self.end_time) - as_aware(self.start_time) >= minimum_duration

    def refusal(self, minimum_duration: timedelta) -> Refusal | None:
        """Why the session is not worth keeping, or ``None`` when it is. Never
        ``END_BEFORE_START``: such a session cannot be built.

        Judged on the Page Views recorded since loading, so a caller holding a stored
        session must also count the ones already stored.
        """
        if not self.lasted(minimum_duration):
            return Refusal.TOO_SHORT
        if not self._new_page_views:
            return Refusal.NO_PAGE_VIEW
        return None

    @property
    def new_page_views(self) -> list[PageView]:
        """The Page Views recorded since the session was loaded, for the repository to insert."""
        return list(self._new_page_views)

    def record_page_views(self, page_views: list[PageView]) -> None:
        self._new_page_views.extend(page_views)
