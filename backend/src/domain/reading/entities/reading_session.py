"""
ReadingSession aggregate root.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from src.domain.common.aggregate_root import AggregateRoot
from src.domain.common.exceptions import DomainError
from src.domain.common.time import as_aware
from src.domain.common.value_objects import (
    BookId,
    ContentHash,
    ReadingSessionId,
    UserId,
    XPointRange,
)
from src.domain.common.value_objects.position import Position
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.session_offsets import ReadingPlace, SessionOffsets


@dataclass
class ReadingSession(AggregateRoot[ReadingSessionId]):
    """
    Reading session aggregate root.

    Represents a continuous reading session recorded by an e-reader.

    Business Rules:
    - Start time must be before end time
    - Duration is computed from start/end times
    - Start page must be <= end page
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

    # Position tracking (optional)
    start_xpoint: XPointRange | None = None
    offsets: SessionOffsets | None = None
    start_page: int | None = None
    end_page: int | None = None
    start_position: Position | None = None
    end_position: Position | None = None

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

        if self.start_page is not None and self.end_page is not None:
            if self.end_page < self.start_page:
                raise DomainError("End page must be >= start page")
            if self.start_page < 0 or self.end_page < 0:
                raise DomainError("Page numbers cannot be negative")

        hash_input = f"{self.book_id}|{self.user_id}|{self.start_time}|{self.device_id or ''}"
        self.content_hash = ContentHash.compute(hash_input)

    @classmethod
    def create(
        cls,
        user_id: UserId,
        book_id: BookId,
        start_time: datetime,
        end_time: datetime,
        start_page: int | None = None,
        end_page: int | None = None,
        start_xpoint: XPointRange | None = None,
        offsets: SessionOffsets | None = None,
        start_position: Position | None = None,
        end_position: Position | None = None,
        device_id: str | None = None,
    ) -> "ReadingSession":
        """
        Factory method for creating a new reading session.

        Args:
            user_id: User who read
            book_id: Book that was read
            start_time: Session start time
            end_time: Session end time
            start_page: Optional starting page
            end_page: Optional ending page
            start_xpoint: Optional XPoint range
            offsets: Optional Character Offsets of where it began and where it ended
            start_position: Optional start Position
            end_position: Optional end Position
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
            start_page=start_page,
            end_page=end_page,
            start_xpoint=start_xpoint,
            offsets=offsets,
            start_position=start_position,
            end_position=end_position,
            device_id=device_id,
            _highlight_ids=[],
        )

    def extend_to(
        self,
        moment: datetime,
        place: ReadingPlace | None = None,
        position: Position | None = None,
        page: int | None = None,
    ) -> None:
        """Carry an ongoing session forward to where the reader now is.

        The end time only ever moves forward: a write that overtook another can
        offer an earlier moment, and taking it would shorten a session that really
        did run that long. ``end_position`` becomes where the reader *is*, since
        reading progress is read from it. The xpoint range keeps the furthest chapter
        reached -- ``XPoint`` has no ordering finer than that to refuse a backward
        move with -- and ``offsets`` are always those of the stored xpoints, both
        ``None`` once either end names no place in the book. Only a session that
        began with a range is given a new end.
        """
        if as_aware(moment) < as_aware(self.start_time):
            raise DomainError("A reading session cannot be extended to before it started")

        self.end_time = max(as_aware(self.end_time), as_aware(moment))

        if position is not None:
            self.end_position = position

        if page is not None:
            if self.start_page is None:
                self.start_page = page
            self.end_page = page if self.end_page is None else max(self.end_page, page)

        if place is not None and self.start_xpoint is not None:
            self._end_at(self.start_xpoint, place)

    def _end_at(self, xpoints: XPointRange, place: ReadingPlace) -> None:
        # Ranged from the end rather than the start, so the refusal that leaves the
        # range alone is "behind where the reader has already been" rather than the
        # far weaker "behind where the sitting opened".
        try:
            XPointRange(start=xpoints.end, end=place.xpoint)
            extended = XPointRange(start=xpoints.start, end=place.xpoint)
        except ValueError:
            return
        self.start_xpoint = extended
        self.offsets = (
            SessionOffsets(start=self.offsets.start, end=place.offset)
            if self.offsets is not None and place.offset is not None
            else None
        )

    def is_worth_keeping(self, minimum_duration: timedelta) -> bool:
        """Whether the session lasted ``minimum_duration`` and went anywhere.

        The filters the KOReader sync applies before storing a session, so a book
        opened and closed again records nothing from either reader. Positions decide
        when the session has any; otherwise its xpoint range or its pages do.
        """
        if as_aware(self.end_time) - as_aware(self.start_time) < minimum_duration:
            return False
        if self.start_position is not None or self.end_position is not None:
            return self.start_position != self.end_position
        xpoints_moved = self.start_xpoint is not None and (
            self.start_xpoint.start != self.start_xpoint.end
        )
        return xpoints_moved or self.start_page != self.end_page

    @property
    def new_page_views(self) -> list[PageView]:
        """The Page Views recorded since the session was loaded, for the repository to insert."""
        return list(self._new_page_views)

    def record_page_views(self, page_views: list[PageView]) -> None:
        self._new_page_views.extend(page_views)
