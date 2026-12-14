"""Read model for "where should the Web Reader open this book?": the Stop of the
reader's latest Reading Session of it, from any device."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol

from src.application.web_reader.locators import Locator
from src.domain.common.value_objects import XPoint
from src.domain.common.value_objects.ids import BookId, UserId


class ResumeSource(StrEnum):
    """Which reader recorded the Reading Session being resumed from."""

    WEB = "web"
    EREADER = "ereader"


@dataclass(frozen=True)
class LatestStop:
    """Where the reader's latest Reading Session of a book stopped, and who recorded it."""

    xpoint: XPoint
    ended_at: datetime
    device_id: str


@dataclass(frozen=True)
class ResumableBook:
    """A book's EPUB file, and the Stop of its latest Reading Session if it has one."""

    ebook_file: str
    latest_stop: LatestStop | None


@dataclass(frozen=True)
class ResumePosition:
    """The latest Stop as a caret Locator in the EPUB's container paths."""

    locator: Locator
    source: ResumeSource
    recorded_at: datetime


class ResumePositionQueryProtocol(Protocol):
    """Port reading the latest Stop of a book."""

    async def resumable_book(self, book_id: BookId, user_id: UserId) -> ResumableBook | None:
        """Return the book and its latest Stop, or ``None`` if the user has no such book."""
        ...
