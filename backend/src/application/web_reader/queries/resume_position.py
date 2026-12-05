"""Read model for "where should the web reader open this book?".

Not the same question as "what did the browser last store". Somebody who read
three chapters on their e-reader last night has no browser position for those
chapters at all, so both stored places are weighed and the later one wins.

Nothing is derived here: every reading session stores the Locator of where it
stopped, and this read serves it.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import BookId, UserId


class ResumeSource(StrEnum):
    """Which reader the position being resumed from came from."""

    WEB = "web"
    KOREADER = "koreader"


@dataclass(frozen=True)
class BrowserPosition:
    """Where the browser last stored this reader, as it sent it.

    Its locator is the navigator's own document, whose href names this API's
    resource URL; a ``DevicePosition``'s is in the EPUB's container paths.
    """

    locator: Mapping[str, Any]
    recorded_at: datetime


@dataclass(frozen=True)
class DevicePosition:
    """Where the latest reading session another device wrote stopped."""

    locator: Locator
    ended_at: datetime


@dataclass(frozen=True)
class ResumeCandidates:
    """Both stored places a book can be resumed from."""

    browser: BrowserPosition | None
    device: DevicePosition | None


class ResumePositionQueryProtocol(Protocol):
    """Port reading both stored places."""

    async def resume_candidates(self, book_id: BookId, user_id: UserId) -> ResumeCandidates | None:
        """Return the book's stored places, or ``None`` if the user has no such book."""
        ...
