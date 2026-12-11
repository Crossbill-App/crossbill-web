"""Placing the Page Views a reader reports in the book, for every reader that reports them."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.application.library.locations import Locator
from src.application.library.protocols.book_locations_service import BookLocations
from src.domain.common.value_objects import BookId, XPointRange
from src.domain.reading.value_objects.page_view import PageView


@dataclass(frozen=True)
class XPointPageView:
    """A screen KOReader reports: the xpoints of its first and last characters."""

    xpoints: XPointRange
    shown_at: datetime
    duration: timedelta


@dataclass(frozen=True)
class LocatorPageView:
    """A screen the Web Reader reports: quotes of its first and last words."""

    start: Locator
    end: Locator
    shown_at: datetime
    duration: timedelta


ReportedPageView = XPointPageView | LocatorPageView


@dataclass(frozen=True)
class PageViewLimits:
    """Bounds a placed Page View must also keep to."""

    longest: timedelta
    shown_after: datetime
    shown_before: datetime


async def place_reported_page_views(
    book_locations: BookLocations,
    book_id: BookId,
    reports: Sequence[ReportedPageView],
    limits: PageViewLimits | None = None,
) -> list[PageView]:
    """The reported Page Views placed in the book; each one dropped is logged with a reason."""
    raise NotImplementedError
