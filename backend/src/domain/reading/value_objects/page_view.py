"""PageView value object."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import CharacterRange, XPointRange

# Rejects a client's nonsense, not long reading: nobody leaves one page up for a day.
MAX_PAGE_VIEW_DURATION_MS = 24 * 60 * 60 * 1000


@dataclass(frozen=True)
class PageView:
    """One appearance of a page on screen during a Reading Session."""

    xpoints: XPointRange
    offsets: CharacterRange
    shown_at: datetime
    duration_ms: int

    def __post_init__(self) -> None:
        if not 0 <= self.duration_ms <= MAX_PAGE_VIEW_DURATION_MS:
            raise DomainError("A Page View lasts between no time and a day")

    @property
    def duration(self) -> timedelta:
        return timedelta(milliseconds=self.duration_ms)

    @property
    def ended_at(self) -> datetime:
        return self.shown_at + self.duration
