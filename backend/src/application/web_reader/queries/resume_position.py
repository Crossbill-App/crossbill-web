"""Read model for "where should the web reader open this book?".

Not the same question as "what did the Web Reader last store". Somebody who read
three chapters on their e-reader last night has no Web Reader position for those
chapters at all, so both stored places are weighed and the later one wins.

The Web Reader's place is stored as a Locator. A reading session stores only the
xpoint where it stopped, so its Locator is derived when it is the one answered.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from src.application.web_reader.locators import Locator
from src.domain.common.value_objects import XPoint
from src.domain.common.value_objects.ids import BookId, UserId


class ResumeSource(StrEnum):
    """Which reader the position being resumed from came from."""

    WEB = "web"
    EREADER = "ereader"


@dataclass(frozen=True)
class BrowserPosition:
    """Where the Web Reader last stored this reader, as it sent it.

    Its locator is the navigator's own document, whose href names this API's
    resource URL; an ``EreaderPosition``'s is in the EPUB's container paths.
    """

    locator: Mapping[str, Any]
    recorded_at: datetime


@dataclass(frozen=True)
class EreaderStop:
    """Where the latest reading session an e-reader wrote stopped."""

    xpoint: XPoint
    ended_at: datetime


@dataclass(frozen=True)
class EreaderPosition:
    """Where the latest reading session an e-reader wrote stopped, as a caret Locator."""

    locator: Locator
    ended_at: datetime


@dataclass(frozen=True)
class ResumeCandidates:
    """Both stored places a book can be resumed from, and the EPUB file they lie in."""

    ebook_file: str
    browser: BrowserPosition | None
    ereader: EreaderStop | None


class ResumePositionQueryProtocol(Protocol):
    """Port reading both stored places."""

    async def resume_candidates(self, book_id: BookId, user_id: UserId) -> ResumeCandidates | None:
        """Return the book's stored places, or ``None`` if the user has no such book."""
        ...
