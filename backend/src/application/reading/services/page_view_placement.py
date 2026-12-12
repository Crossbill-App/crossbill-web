"""Placing the Page Views a reader reports in the book, for every reader that reports them."""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

import structlog

from src.domain.common.value_objects import BookId, CharacterOffset, CharacterRange, XPointRange
from src.domain.reading.value_objects.page_view import MAX_PAGE_VIEW_DURATION_MS, PageView

logger = structlog.get_logger(__name__)


class ReportedPageView(Protocol):
    """A screen a reader reports, before it is placed in the book."""

    @property
    def shown_at(self) -> datetime: ...

    @property
    def duration_ms(self) -> int: ...


@dataclass(frozen=True)
class PageViewPlace:
    """Where in the book a reported Page View was placed."""

    xpoints: XPointRange
    offsets: CharacterRange


@dataclass(frozen=True)
class PageViewLimits:
    """Bounds a placed Page View must also keep to."""

    longest: timedelta
    shown_after: datetime
    shown_before: datetime


class PageViewRefusal(StrEnum):
    """Why a reported Page View is not stored."""

    NOT_IN_BOOK = "not_in_book"
    NOT_EXACT = "not_exact"
    END_BEFORE_START = "end_before_start"
    OUTSIDE_SHOWN_WINDOW = "outside_shown_window"
    LONGER_THAN_LIMIT = "longer_than_limit"
    LATE = "late"


def place_between(
    xpoints: XPointRange, start: CharacterOffset, end: CharacterOffset
) -> PageViewPlace | PageViewRefusal:
    """The place from ``start`` to ``end``, refused when the end comes first."""
    if end < start:
        return PageViewRefusal.END_BEFORE_START
    return PageViewPlace(xpoints, CharacterRange(start, end))


async def place_reported_page_views[R: ReportedPageView](
    book_id: BookId,
    reports: Sequence[R],
    place: Callable[[R], PageViewPlace | PageViewRefusal],
    limits: PageViewLimits | None = None,
) -> list[PageView]:
    """The reported Page Views placed in the book; each one refused is logged with a reason."""
    outcomes = await asyncio.to_thread(
        lambda: [_placed(place, report, limits) for report in reports]
    )
    placed: list[PageView] = []
    for report, outcome in zip(reports, outcomes, strict=True):
        if isinstance(outcome, PageViewRefusal):
            logger.warning(
                "refusing_page_view",
                book_id=book_id.value,
                reason=outcome,
                shown_at=report.shown_at,
            )
        else:
            placed.append(outcome)
    return placed


def _placed[R: ReportedPageView](
    place: Callable[[R], PageViewPlace | PageViewRefusal], report: R, limits: PageViewLimits | None
) -> PageView | PageViewRefusal:
    if (refusal := _refusal_by_time(report, limits)) is not None:
        return refusal
    where = place(report)
    if isinstance(where, PageViewRefusal):
        return where
    return PageView(
        xpoints=where.xpoints,
        offsets=where.offsets,
        shown_at=report.shown_at,
        duration_ms=report.duration_ms,
    )


def _refusal_by_time(
    report: ReportedPageView, limits: PageViewLimits | None
) -> PageViewRefusal | None:
    if report.duration_ms < 0:
        return PageViewRefusal.END_BEFORE_START
    if report.duration_ms > MAX_PAGE_VIEW_DURATION_MS:
        return PageViewRefusal.LONGER_THAN_LIMIT
    if limits is None:
        return None
    if not limits.shown_after <= report.shown_at <= limits.shown_before:
        return PageViewRefusal.OUTSIDE_SHOWN_WINDOW
    if report.duration_ms > limits.longest / timedelta(milliseconds=1):
        return PageViewRefusal.LONGER_THAN_LIMIT
    return None
