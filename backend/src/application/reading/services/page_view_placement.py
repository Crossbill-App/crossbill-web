"""Placing the Page Views a reader reports in the book, for every reader that reports them."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum

import structlog

from src.application.library.locations import (
    Locator,
    LocatorNotFoundError,
    Placement,
    PlacementConfidence,
)
from src.application.library.protocols.book_locations_service import BookLocations
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import BookId, CharacterRange, XPointRange
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class XPointPageView:
    """A screen KOReader reports: the xpoints of its first and last characters."""

    xpoints: XPointRange
    shown_at: datetime
    duration_ms: int


@dataclass(frozen=True)
class LocatorPageView:
    """A screen the Web Reader reports: quotes of its first and last words."""

    start: Locator
    end: Locator
    shown_at: datetime
    duration_ms: int


ReportedPageView = XPointPageView | LocatorPageView


@dataclass(frozen=True)
class PageViewLimits:
    """Bounds a placed Page View must also keep to."""

    longest: timedelta
    shown_after: datetime
    shown_before: datetime


class PageViewDrop(StrEnum):
    """Why a reported Page View is not stored."""

    NOT_IN_BOOK = "not_in_book"
    NOT_EXACT = "not_exact"
    OUTSIDE_SHOWN_WINDOW = "outside_shown_window"
    LONGER_THAN_LIMIT = "longer_than_limit"
    MALFORMED = "malformed"
    LATE = "late"


async def place_reported_page_views(
    book_locations: BookLocations,
    book_id: BookId,
    reports: Sequence[ReportedPageView],
    limits: PageViewLimits | None = None,
) -> list[PageView]:
    """The reported Page Views placed in the book; each one dropped is logged with a reason."""
    outcomes = await asyncio.to_thread(
        lambda: [_placed(book_locations, report, limits) for report in reports]
    )
    placed: list[PageView] = []
    for report, outcome in zip(reports, outcomes, strict=True):
        if isinstance(outcome, PageViewDrop):
            logger.warning(
                "dropping_page_view",
                book_id=book_id.value,
                reason=outcome,
                shown_at=report.shown_at,
            )
        else:
            placed.append(outcome)
    return placed


def _placed(
    book_locations: BookLocations, report: ReportedPageView, limits: PageViewLimits | None
) -> PageView | PageViewDrop:
    if limits is not None and (exceeded := _exceeded(limits, report)) is not None:
        return exceeded
    try:
        span = _span(book_locations, report)
        if isinstance(span, PageViewDrop):
            return span
        xpoints, offsets = span
        return PageView(
            xpoints=xpoints,
            offsets=offsets,
            shown_at=report.shown_at,
            duration_ms=report.duration_ms,
        )
    except DomainError:
        return PageViewDrop.MALFORMED


def _span(
    book_locations: BookLocations, report: ReportedPageView
) -> tuple[XPointRange, CharacterRange] | PageViewDrop:
    match report:
        case XPointPageView():
            offsets = book_locations.range_of(report.xpoints)
            if offsets is None:
                return PageViewDrop.NOT_IN_BOOK
            return report.xpoints, offsets
        case LocatorPageView():
            first_words = _exactly_placed(book_locations, report.start)
            if isinstance(first_words, PageViewDrop):
                return first_words
            last_words = _exactly_placed(book_locations, report.end)
            if isinstance(last_words, PageViewDrop):
                return last_words
            return (
                XPointRange(first_words.xpoints.start, last_words.xpoints.end),
                CharacterRange(first_words.offsets.start, last_words.offsets.end),
            )


def _exactly_placed(book_locations: BookLocations, locator: Locator) -> Placement | PageViewDrop:
    """A Page View is counted in characters, so a progression's approximate place will
    not do, nor a quote that may name words on another page."""
    try:
        placement = book_locations.place(locator)
    except LocatorNotFoundError:
        return PageViewDrop.NOT_IN_BOOK
    if placement.confidence is not PlacementConfidence.EXACT:
        return PageViewDrop.NOT_EXACT
    return placement


def _exceeded(limits: PageViewLimits, report: ReportedPageView) -> PageViewDrop | None:
    if not limits.shown_after <= report.shown_at <= limits.shown_before:
        return PageViewDrop.OUTSIDE_SHOWN_WINDOW
    if report.duration_ms > limits.longest / timedelta(milliseconds=1):
        return PageViewDrop.LONGER_THAN_LIMIT
    return None
