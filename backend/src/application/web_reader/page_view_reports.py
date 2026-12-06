"""Placing the Page Views the Web Reader reports with each reading position."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.common.threads import each_in_thread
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

# A Page View is counted in characters, so both of its edges must be placed exactly:
# a progression only approximates one (ADR-0004, Amendment 9), and an ambiguous quote
# may name words on another page.
ACCEPTED_CONFIDENCE = frozenset({PlacementConfidence.EXACT})

# A failed batch is resent with the next write, so a screen can wait to be sent
# while the reader is away, but not for days.
MAX_SHOWN_MS_BEFORE_SEND = 24 * 60 * 60 * 1000


@dataclass(frozen=True)
class PageViewReport:
    """One screen the Web Reader showed: quotes of its first and last words, and when."""

    start: Locator
    end: Locator
    shown_ms_before_send: int
    duration_ms: int


class _UnplaceableError(Exception):
    pass


async def placed_page_views(
    book_locations: BookLocations,
    book_id: BookId,
    now: datetime,
    reports: list[PageViewReport],
    idle_gap: timedelta,
) -> list[PageView]:
    """The reported Page Views placed in the book; one that cannot be placed is dropped and logged.

    So is one on screen longer than ``idle_gap``: a page held past the gap between two
    sessions is not being read.
    """
    edges = [edge for report in reports for edge in (report.start, report.end)]
    placements = await each_in_thread(
        dict(enumerate(edges)), lambda locator: _placed(book_locations, locator)
    )
    placed: list[PageView] = []
    for n, report in enumerate(reports):
        try:
            start, end = placements[2 * n], placements[2 * n + 1]
            placed.append(_page_view(report, start, end, now, idle_gap))
        except _UnplaceableError as exc:
            logger.warning("dropping_page_view", book_id=book_id.value, reason=str(exc))
    return placed


def _placed(book_locations: BookLocations, locator: Locator) -> Placement | None:
    try:
        return book_locations.place(locator)
    except LocatorNotFoundError:
        return None


def _exactly_placed(placement: Placement | None) -> Placement:
    if placement is None:
        raise _UnplaceableError("not_in_book")
    if placement.confidence not in ACCEPTED_CONFIDENCE:
        raise _UnplaceableError(f"{placement.confidence.value}_placement")
    return placement


def _page_view(
    report: PageViewReport,
    start: Placement | None,
    end: Placement | None,
    now: datetime,
    idle_gap: timedelta,
) -> PageView:
    first_words, last_words = _exactly_placed(start), _exactly_placed(end)
    if not 0 <= report.shown_ms_before_send <= MAX_SHOWN_MS_BEFORE_SEND:
        raise _UnplaceableError("shown_time_out_of_range")
    try:
        page_view = PageView(
            xpoints=XPointRange(first_words.xpoints.start, last_words.xpoints.end),
            offsets=CharacterRange(first_words.offsets.start, last_words.offsets.end),
            shown_at=now - timedelta(milliseconds=report.shown_ms_before_send),
            duration_ms=report.duration_ms,
        )
    except DomainError as exc:
        raise _UnplaceableError("unplaceable") from exc
    if page_view.duration > idle_gap:
        raise _UnplaceableError("longer_than_idle_gap")
    return page_view
