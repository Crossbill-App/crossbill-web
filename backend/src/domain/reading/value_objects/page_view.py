"""PageView value object."""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import CharacterRange, XPointRange

# Refuses a client's nonsense, not long reading: nobody leaves one page up for a day.
_MAX_PAGE_VIEW_DURATION_MS = 24 * 60 * 60 * 1000


class PageViewRefusal(StrEnum):
    """Why a reported Page View is not stored."""

    NOT_IN_BOOK = "not_in_book"
    NOT_EXACT = "not_exact"
    END_BEFORE_START = "end_before_start"
    OUTSIDE_SHOWN_WINDOW = "outside_shown_window"
    LONGER_THAN_LIMIT = "longer_than_limit"
    LATE = "late"


@dataclass(frozen=True)
class PageView:
    """One appearance of a page on screen during a Reading Session."""

    xpoints: XPointRange
    offsets: CharacterRange
    shown_at: datetime
    duration_ms: int

    def __post_init__(self) -> None:
        if (refusal := self.duration_refusal(self.duration_ms)) is not None:
            raise DomainError(f"A Page View lasts between no time and a day: {refusal}")

    @staticmethod
    def duration_refusal(duration_ms: int) -> PageViewRefusal | None:
        """Why a Page View this long is refused, or ``None`` when it is not."""
        if duration_ms < 0:
            return PageViewRefusal.END_BEFORE_START
        if duration_ms > _MAX_PAGE_VIEW_DURATION_MS:
            return PageViewRefusal.LONGER_THAN_LIMIT
        return None

    @property
    def duration(self) -> timedelta:
        return timedelta(milliseconds=self.duration_ms)

    @property
    def ended_at(self) -> datetime:
        return self.shown_at + self.duration
