"""Placing the Page Views the Web Reader reports with each reading position."""

from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.library.protocols.book_offsets_service import BookOffsets
from src.application.reading.page_view_placement import place_page_view
from src.application.web_reader.anchors import (
    AnchorConfidence,
    AnchorMatch,
    AnchorResolutionError,
    AnchorSource,
    Locator,
)
from src.application.web_reader.protocols.position_anchor_service import (
    PositionAnchorServiceProtocol,
)
from src.domain.common.value_objects import BookId, XPointRange
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)

# No progression: a Page View is counted in characters, which a progression only
# approximates (ADR-0004, Amendment 9).
MINIMUM_PAGE_VIEW_CONFIDENCE = {
    AnchorSource.QUOTE: AnchorConfidence.HIGHLIGHT_ONLY,
    AnchorSource.ELEMENT: AnchorConfidence.HIGHLIGHT_ONLY,
}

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
    anchor_service: PositionAnchorServiceProtocol,
    book_id: BookId,
    epub_content: bytes,
    book_offsets: BookOffsets,
    now: datetime,
    reports: list[PageViewReport],
) -> list[PageView]:
    """The reported Page Views placed in the book; one that cannot be placed is dropped and logged."""
    if not reports:
        return []
    edges = [edge for report in reports for edge in (report.start, report.end)]
    try:
        matches = await anchor_service.xpoint_ranges_for_locators(
            epub_content, dict(enumerate(edges))
        )
    except AnchorResolutionError as exc:
        logger.warning(
            "dropping_page_views", book_id=book_id.value, count=len(reports), reason=str(exc)
        )
        return []
    placed: list[PageView] = []
    for n, report in enumerate(reports):
        try:
            start, end = matches[2 * n], matches[2 * n + 1]
            placed.append(_page_view(report, start, end, book_offsets, now))
        except _UnplaceableError as exc:
            logger.warning("dropping_page_view", book_id=book_id.value, reason=str(exc))
    return placed


def _firmly_anchored(match: AnchorMatch | None) -> AnchorMatch:
    if match is None:
        raise _UnplaceableError("not_in_book")
    floor = MINIMUM_PAGE_VIEW_CONFIDENCE.get(match.anchored_by)
    if floor is None:
        raise _UnplaceableError(f"anchored_by_{match.anchored_by.value}")
    if match.confidence < floor:
        raise _UnplaceableError("weak_anchor")
    return match


def _page_view(
    report: PageViewReport,
    start: AnchorMatch | None,
    end: AnchorMatch | None,
    book_offsets: BookOffsets,
    now: datetime,
) -> PageView:
    first_words = _firmly_anchored(start).xpoints.start
    last_words = _firmly_anchored(end).xpoints.end
    if not 0 <= report.shown_ms_before_send <= MAX_SHOWN_MS_BEFORE_SEND:
        raise _UnplaceableError("shown_time_out_of_range")
    try:
        xpoints = XPointRange(first_words, last_words)
    except ValueError as exc:
        raise _UnplaceableError("unplaceable") from exc
    page_view = place_page_view(
        book_offsets,
        xpoints,
        shown_at=now - timedelta(milliseconds=report.shown_ms_before_send),
        duration_ms=report.duration_ms,
    )
    if page_view is None:
        raise _UnplaceableError("unplaceable")
    return page_view
