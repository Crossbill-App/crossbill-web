"""Recording Reading Sessions, whichever reader they come from."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.library.locations import Locator
from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.placement import Stop, stopping_place
from src.application.reading.protocols.reading_session_store import ReadingSessionStoreProtocol
from src.application.reading.services.page_view_placement import (
    PageViewLimits,
    ReportedPageView,
    log_dropped_page_view,
    placed_page_views,
)
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import BookId, ReadingSessionId, UserId
from src.domain.reading.entities.reading_session import ReadingSession, Refusal
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ReportedSession:
    """A whole Reading Session as a reader reports it, its Page Views not yet placed."""

    start_time: datetime
    end_time: datetime
    device_id: str
    page_views: Sequence[ReportedPageView]


@dataclass(frozen=True)
class RecordedSessions:
    """What became of a batch of whole Reading Sessions."""

    created_count: int
    skipped_duplicate_count: int
    refused_count: int


class ReadingSessionRecorder:
    """Places Page Views, keeps or refuses Reading Sessions and stores them.

    A session reaches it whole, through :meth:`record_sessions`, or as it goes on,
    through :meth:`begin`, :meth:`extend`, :meth:`add_page_views` and :meth:`end`.
    Nothing here commits: the calling use case does.
    """

    def __init__(self, store: ReadingSessionStoreProtocol, minimum_reading_time: timedelta) -> None:
        self.store = store
        self.minimum_reading_time = minimum_reading_time

    async def place_page_views(
        self,
        book_id: BookId,
        book_locations: BookLocations,
        reports: Sequence[ReportedPageView],
        limits: PageViewLimits | None = None,
    ) -> list[PageView]:
        """The reported Page Views the book places; each of the others is logged and dropped."""
        if not reports:
            return []
        return await asyncio.to_thread(placed_page_views, book_locations, book_id, reports, limits)

    def drop_page_views(self, book_id: BookId, page_views: Sequence[PageView], reason: str) -> None:
        """Log placed Page Views that no session takes."""
        for page_view in page_views:
            log_dropped_page_view(book_id, page_view.shown_at, reason)

    async def record_sessions(
        self,
        book_id: BookId,
        user_id: UserId,
        book_locations: BookLocations,
        sessions: Sequence[ReportedSession],
    ) -> RecordedSessions:
        """Store the whole sessions worth keeping, each stopped at its Page View shown last.

        A session stored before, by its content hash, is skipped.
        """
        kept = await asyncio.to_thread(
            self._kept_sessions, book_id, user_id, book_locations, sessions
        )
        created = await self.store.create_sessions(user_id, kept)
        return RecordedSessions(
            created_count=created,
            skipped_duplicate_count=len(kept) - created,
            refused_count=len(sessions) - len(kept),
        )

    async def resume(self, session_id: ReadingSessionId, user_id: UserId) -> ReadingSession | None:
        """The user's stored session, to go on with; ``None`` if it is gone."""
        return await self.store.load(session_id, user_id)

    async def begin(
        self,
        book_id: BookId,
        user_id: UserId,
        device_id: str,
        at: datetime,
        stop: Stop,
        page_views: Sequence[PageView],
    ) -> ReadingSession:
        """Store a session that begins at ``at``, stopped at ``stop``."""
        session = ReadingSession.create(
            user_id=user_id,
            book_id=book_id,
            start_time=at,
            end_time=at,
            stopped_at=stop.place,
            device_id=device_id,
        )
        session.record_page_views(page_views)
        session.id = await self.store.insert(session, stop.locator)
        session.page_views_stored()
        return session

    async def extend(
        self,
        session: ReadingSession,
        to: datetime,
        stop: Stop | None,
        page_views: Sequence[PageView],
    ) -> bool:
        """Carry a stored session forward to ``to``, stopped at ``stop`` if it moved.

        ``False`` when its row is gone, and nothing is stored.
        """
        session.extend_to(to, place=stop.place if stop else None)
        session.record_page_views(page_views)
        if not await self.store.update(session, stop.locator if stop else None):
            return False
        session.page_views_stored()
        return True

    async def add_page_views(self, session: ReadingSession, page_views: Sequence[PageView]) -> None:
        """Store Page Views on a stored session without rewriting its row."""
        if not page_views:
            return
        session.record_page_views(page_views)
        await self.store.add_page_views(session)
        session.page_views_stored()

    async def end(self, session: ReadingSession) -> Refusal | None:
        """Keep a stored session that has ended, or delete it and say why."""
        reason = self._refusal(session)
        if reason is not None:
            await self.store.delete(session)
        return reason

    def _kept_sessions(
        self,
        book_id: BookId,
        user_id: UserId,
        book_locations: BookLocations,
        reported: Sequence[ReportedSession],
    ) -> list[tuple[ReadingSession, Locator]]:
        """The sessions to store, each with the Locator of where it stopped.

        Two refusals come before there is an entity to ask: one without a Page View
        has no stop to be created at, and one that ends before it starts cannot be
        created at all.
        """
        kept: list[tuple[ReadingSession, Locator]] = []
        for report in reported:
            page_views = placed_page_views(book_locations, book_id, report.page_views)
            stop = stopping_place(book_locations, page_views)
            if stop is None:
                self._log_refusal(Refusal.NO_PAGE_VIEW, book_id, report)
                continue
            try:
                session = ReadingSession.create(
                    user_id=user_id,
                    book_id=book_id,
                    start_time=report.start_time,
                    end_time=report.end_time,
                    stopped_at=stop.place,
                    device_id=report.device_id,
                )
            except DomainError:
                self._log_refusal(Refusal.END_BEFORE_START, book_id, report)
                continue
            session.record_page_views(page_views)
            if self._refusal(session) is None:
                kept.append((session, stop.locator))
        return kept

    def _refusal(self, session: ReadingSession) -> Refusal | None:
        """Why the session is not kept, logged; ``None`` when it is kept."""
        reason = session.refusal(self.minimum_reading_time)
        if reason is not None:
            self._log_refusal(reason, session.book_id, session)
        return reason

    def _log_refusal(
        self, reason: Refusal, book_id: BookId, session: ReadingSession | ReportedSession
    ) -> None:
        logger.info(
            "refusing_reading_session",
            reason=reason,
            book_id=book_id.value,
            start_time=session.start_time,
            end_time=session.end_time,
            device_id=session.device_id,
        )
