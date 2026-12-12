"""Placing the Page Views a reader reports in the book, for every reader that reports them."""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Protocol

import structlog

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import BookId, CharacterRange, XPointRange
from src.domain.reading.value_objects.page_view import PageView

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


class PageViewDrop(StrEnum):
    """Why a reported Page View is not stored."""

    NOT_IN_BOOK = "not_in_book"
    NOT_EXACT = "not_exact"
    OUTSIDE_SHOWN_WINDOW = "outside_shown_window"
    LONGER_THAN_LIMIT = "longer_than_limit"
    MALFORMED = "malformed"
    LATE = "late"


async def place_reported_page_views[R: ReportedPageView](
    book_id: BookId,
    reports: Sequence[R],
    place: Callable[[R], PageViewPlace | PageViewDrop],
    limits: PageViewLimits | None = None,
) -> list[PageView]:
    """The reported Page Views placed in the book; each one dropped is logged with a reason."""
    outcomes = await asyncio.to_thread(
        lambda: [_placed(place, report, limits) for report in reports]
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


def _placed[R: ReportedPageView](
    place: Callable[[R], PageViewPlace | PageViewDrop], report: R, limits: PageViewLimits | None
) -> PageView | PageViewDrop:
    if limits is not None and (exceeded := _exceeded(limits, report)) is not None:
        return exceeded
    try:
        where = place(report)
        if isinstance(where, PageViewDrop):
            return where
        return PageView(
            xpoints=where.xpoints,
            offsets=where.offsets,
            shown_at=report.shown_at,
            duration_ms=report.duration_ms,
        )
    except DomainError:
        return PageViewDrop.MALFORMED


def _exceeded(limits: PageViewLimits, report: ReportedPageView) -> PageViewDrop | None:
    if not limits.shown_after <= report.shown_at <= limits.shown_before:
        return PageViewDrop.OUTSIDE_SHOWN_WINDOW
    if report.duration_ms > limits.longest / timedelta(milliseconds=1):
        return PageViewDrop.LONGER_THAN_LIMIT
    return None
