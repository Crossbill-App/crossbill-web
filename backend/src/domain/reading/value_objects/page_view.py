"""PageView value object."""

from dataclasses import dataclass
from datetime import datetime

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import XPoint

# Rejects a client's nonsense, not long reading: nobody leaves one page up for a day.
MAX_PAGE_VIEW_DURATION_MS = 24 * 60 * 60 * 1000


@dataclass(frozen=True)
class PageView:
    """One appearance of a page on screen during a Reading Session.

    ``start_offset`` and ``end_offset`` count characters from the start of the
    book.
    """

    start_xpoint: XPoint
    end_xpoint: XPoint
    start_offset: int
    end_offset: int
    shown_at: datetime
    duration_ms: int

    def __post_init__(self) -> None:
        if not 0 <= self.duration_ms <= MAX_PAGE_VIEW_DURATION_MS:
            raise DomainError("A Page View lasts between no time and a day")
        if self.end_offset < self.start_offset:
            raise DomainError("A Page View cannot end before it starts")
