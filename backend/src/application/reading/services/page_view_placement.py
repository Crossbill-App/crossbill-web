"""Placing the Page Views a reader sends in the book, for every reader that sends them."""

import asyncio
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Protocol

import structlog

from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    CharacterRange,
    Placement,
    XPointRange,
)
from src.domain.reading.value_objects.page_view import PageView, PageViewRefusal

logger = structlog.get_logger(__name__)


class ReceivedPageView(Protocol):
    """A Page View as the server received it, before it is placed in the book."""

    @property
    def shown_at(self) -> datetime: ...

    @property
    def duration_ms(self) -> int: ...


@dataclass(frozen=True)
class PageViewLimits:
    """Bounds a placed Page View must also keep to."""

    idle_gap: timedelta
    shown_after: datetime
    shown_before: datetime


def place_between(
    xpoints: XPointRange, start: CharacterOffset, end: CharacterOffset
) -> Placement | PageViewRefusal:
    """The place from ``start`` to ``end``, refused when the end comes first."""
    if end < start:
        return PageViewRefusal.END_BEFORE_START
    return Placement(xpoints, CharacterRange(start, end))


async def place_received_page_views[R: ReceivedPageView](
    book_id: BookId,
    page_views: Sequence[R],
    place: Callable[[R], Placement | PageViewRefusal],
    limits: PageViewLimits | None = None,
) -> list[PageView]:
    """The received Page Views placed in the book; each one refused is logged with a reason."""
    outcomes = await asyncio.to_thread(
        lambda: [_placed(place, page_view, limits) for page_view in page_views]
    )
    placed: list[PageView] = []
    for page_view, outcome in zip(page_views, outcomes, strict=True):
        if isinstance(outcome, PageViewRefusal):
            logger.warning(
                "refusing_page_view",
                book_id=book_id.value,
                reason=outcome,
                shown_at=page_view.shown_at,
            )
        else:
            placed.append(outcome)
    return placed


def _placed[R: ReceivedPageView](
    place: Callable[[R], Placement | PageViewRefusal], page_view: R, limits: PageViewLimits | None
) -> PageView | PageViewRefusal:
    if (refusal := _refusal_by_time(page_view, limits)) is not None:
        return refusal
    where = place(page_view)
    if isinstance(where, PageViewRefusal):
        return where
    return PageView(placement=where, shown_at=page_view.shown_at, duration_ms=page_view.duration_ms)


def _refusal_by_time(
    page_view: ReceivedPageView, limits: PageViewLimits | None
) -> PageViewRefusal | None:
    if (refusal := PageView.duration_refusal(page_view.duration_ms)) is not None:
        return refusal
    if limits is None:
        return None
    if not limits.shown_after <= page_view.shown_at <= limits.shown_before:
        return PageViewRefusal.OUTSIDE_SHOWN_WINDOW
    if page_view.duration_ms > limits.idle_gap / timedelta(milliseconds=1):
        return PageViewRefusal.LONGER_THAN_LIMIT
    return None
