"""Deriving the Readium Locators of stored rows from their xpointers, and storing them.

Every path that writes xpointed rows against an opened EPUB -- the KOReader syncs
and the whole-book backfill -- stores a Locator beside them. A Locator is a derived
view (ADR-0004, *Amendment 6*), and the syncs are plugin-only surface, so a Locator
that will not derive is a null column, never a failed sync: each helper logs and
carries on, answering whether it stored the Locators for a caller that has to know.
"""

from collections.abc import Iterable, Mapping

import structlog

from src.application.common.threads import each_in_thread
from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.protocols.highlight_repository import HighlightRepositoryProtocol
from src.application.reading.protocols.reading_session_repository import (
    ReadingSessionRepositoryProtocol,
)
from src.domain.common.value_objects import BookId, HighlightId, XPointRange
from src.domain.reading.entities.reading_session import ReadingSession

logger = structlog.get_logger(__name__)


async def store_highlight_locators(
    highlight_repository: HighlightRepositoryProtocol,
    book_locations: BookLocations,
    ranges: Mapping[HighlightId, XPointRange],
    book_id: BookId,
) -> bool:
    """Derive each highlight's Locator and store it beside its xpointers; ``False`` if
    that failed."""
    if not ranges:
        return True
    try:
        locators = await each_in_thread(ranges, book_locations.locator_of)
        await highlight_repository.bulk_update_locators(locators)
    except Exception:
        logger.exception(
            "highlight_locator_derivation_failed", book_id=book_id.value, count=len(ranges)
        )
        return False
    return True


async def store_session_locators(
    session_repository: ReadingSessionRepositoryProtocol,
    book_locations: BookLocations,
    sessions: Iterable[ReadingSession],
    book_id: BookId,
) -> bool:
    """Derive the caret Locator of where each session stopped and store it; ``False`` if
    that failed. A session whose stop the book cannot place keeps the Locator it has."""
    stops = {session.id: session.stopped_at.xpoint for session in sessions}
    if not stops:
        return True
    try:
        carets = await each_in_thread(stops, book_locations.caret_at)
        await session_repository.bulk_update_locators(
            {session_id: caret.locator for session_id, caret in carets.items() if caret}
        )
    except Exception:
        logger.exception(
            "reading_session_locator_derivation_failed", book_id=book_id.value, count=len(stops)
        )
        return False
    return True
