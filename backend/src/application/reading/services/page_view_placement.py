"""Placing the Page Views a reader reports in the book, for every reader that reports them."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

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

# A Page View is counted in characters, so a quoted edge must be placed exactly: a
# progression only approximates one (ADR-0004, Amendment 9), and an ambiguous quote
# may name words on another page.
ACCEPTED_CONFIDENCE = frozenset({PlacementConfidence.EXACT})


@dataclass(frozen=True)
class ReportedPageView:
    """One screen a reader showed, as it named the first and last words on it."""

    edges: XPointRange | tuple[Locator, Locator]
    shown_at: datetime
    duration_ms: int


@dataclass(frozen=True)
class PageViewLimits:
    """Bounds a reader may put on the Page Views it reports.

    Attributes:
        now: When the report arrived.
        longest: A Page View on screen longer than this is not being read.
        oldest: How long before ``now`` a Page View may have been shown.
    """

    now: datetime
    longest: timedelta
    oldest: timedelta


class _UnplaceableError(Exception):
    pass


def placed_page_views(
    book_locations: BookLocations,
    book_id: BookId,
    reports: Sequence[ReportedPageView],
    limits: PageViewLimits | None = None,
) -> list[PageView]:
    """The reported Page Views placed in the book; one that cannot be is dropped and logged.

    Synchronous CPU work: call it off the event loop.
    """
    placed: list[PageView] = []
    for report in reports:
        try:
            placed.append(_page_view(book_locations, report, limits))
        except _UnplaceableError as exc:
            log_dropped_page_view(book_id, report.shown_at, reason=str(exc))
    return placed


def log_dropped_page_view(book_id: BookId, shown_at: datetime, reason: str) -> None:
    """The one log line a Page View that is not stored leaves, whoever reported it."""
    logger.warning("dropping_page_view", book_id=book_id.value, reason=reason, shown_at=shown_at)


def _page_view(
    book_locations: BookLocations, report: ReportedPageView, limits: PageViewLimits | None
) -> PageView:
    xpoints, offsets = _edges(book_locations, report.edges)
    if limits and not limits.now - limits.oldest <= report.shown_at <= limits.now:
        raise _UnplaceableError("shown_time_out_of_range")
    try:
        page_view = PageView(
            xpoints=xpoints,
            offsets=offsets,
            shown_at=report.shown_at,
            duration_ms=report.duration_ms,
        )
    except DomainError as exc:
        raise _UnplaceableError("unplaceable") from exc
    if limits and page_view.duration > limits.longest:
        raise _UnplaceableError("longer_than_limit")
    return page_view


def _edges(
    book_locations: BookLocations, edges: XPointRange | tuple[Locator, Locator]
) -> tuple[XPointRange, CharacterRange]:
    if isinstance(edges, XPointRange):
        offsets = book_locations.range_of(edges)
        if offsets is None:
            raise _UnplaceableError("not_in_book")
        return edges, offsets
    first_words, last_words = (_exactly_placed(book_locations, edge) for edge in edges)
    try:
        return (
            XPointRange(first_words.xpoints.start, last_words.xpoints.end),
            CharacterRange(first_words.offsets.start, last_words.offsets.end),
        )
    except DomainError as exc:
        raise _UnplaceableError("unplaceable") from exc


def _exactly_placed(book_locations: BookLocations, locator: Locator) -> Placement:
    try:
        placement = book_locations.place(locator)
    except LocatorNotFoundError as exc:
        raise _UnplaceableError("not_in_book") from exc
    if placement.confidence not in ACCEPTED_CONFIDENCE:
        raise _UnplaceableError(f"{placement.confidence.value}_placement")
    return placement
