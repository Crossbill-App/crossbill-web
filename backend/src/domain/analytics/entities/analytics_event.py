"""AnalyticsEvent: one thing a User did in the web app, as Crossbill received it."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from src.domain.common.value_objects import BookId, ChapterId, UserId


class FormFactor(StrEnum):
    """The kind of screen the web app was shown on, by the width of its window."""

    PHONE = "phone"
    TABLET = "tablet"
    DESKTOP = "desktop"


@dataclass(frozen=True)
class Viewport:
    """The size of the web app's window, in CSS pixels."""

    width: int
    height: int

    def __post_init__(self) -> None:
        if self.width <= 0 or self.height <= 0:
            raise ValueError("A Viewport has a positive width and height")


@dataclass(frozen=True)
class AnalyticsEvent:
    """An Analytics Event: its name, the Book and Chapter it concerns, and the rest in a payload."""

    user_id: UserId
    name: str
    received_at: datetime
    form_factor: FormFactor
    viewport: Viewport
    user_agent: str | None
    book_id: BookId | None
    chapter_id: ChapterId | None
    payload: Mapping[str, object]
