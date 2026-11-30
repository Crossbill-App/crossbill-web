"""PageView value object."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import XPoint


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
    duration: timedelta

    def __post_init__(self) -> None:
        if self.duration < timedelta(0):
            raise DomainError("A Page View cannot last less than no time")
        if self.end_offset < self.start_offset:
            raise DomainError("A Page View cannot end before it starts")
