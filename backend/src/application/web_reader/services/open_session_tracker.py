"""Which Reading Session a write from the browser belongs to."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.placement import Stop
from src.application.reading.services.page_view_placement import (
    PageViewLimits,
    ReportedPageView,
)
from src.application.reading.services.reading_session_recorder import ReadingSessionRecorder
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, ReadingSessionId, UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.value_objects.page_view import PageView

# A failed batch is resent with the next write, so a screen can wait to be sent
# while the reader is away, but not for days.
OLDEST_PAGE_VIEW = timedelta(days=1)


@dataclass(frozen=True)
class OpenSessionWrite:
    """One accepted or overtaken write, as far as its Reading Session is concerned.

    Attributes:
        open_session: The session the stored position pointed at before this write;
            ``None`` when none was open, or when the book has just been opened.
        overtaken: Whether a later write had already claimed the position.
        reached: Where the reader now is; ``None`` when the write moved no position.
        page_views: The screens shown since the last accepted write, already placed.
        closing: Whether the reader is leaving the book.
    """

    book_id: BookId
    user_id: UserId
    now: datetime
    open_session: ReadingSessionId | None
    overtaken: bool
    reached: Stop | None
    page_views: list[PageView]
    closing: bool


class OpenSessionTracker:
    """Keeps a reader's open Reading Session going from one browser write to the next.

    Opening the book starts a session, each write after that extends it wherever in
    the book it lands, a gap longer than ``idle_gap`` starts a new one, and a closing
    write ends it (ADR-0004, Amendments 10, 11, 15 and 19). The recorder stores
    whatever is decided here and judges a session that ends.
    """

    def __init__(self, recorder: ReadingSessionRecorder, idle_gap: timedelta) -> None:
        self.recorder = recorder
        self.idle_gap = idle_gap

    async def place_page_views(
        self,
        book_id: BookId,
        book_locations: BookLocations,
        reports: Sequence[ReportedPageView],
        now: datetime,
    ) -> list[PageView]:
        """The Page Views sent with a write at ``now`` that the book places.

        One on screen longer than the gap between two sessions is not being read, and
        is dropped with those the book cannot place.
        """
        limits = PageViewLimits(now=now, longest=self.idle_gap, oldest=OLDEST_PAGE_VIEW)
        return await self.recorder.place_page_views(book_id, book_locations, reports, limits)

    async def take(self, write: OpenSessionWrite) -> ReadingSessionId | None:
        """Give the write to the session it belongs to, returning the one now open.

        ``None`` when none is: the write closed it, was overtaken, or moved no
        position and found none open -- a tab closing on a page another tab has long
        since left, for which a session of its own would be a fiction.
        """
        if write.overtaken and not write.page_views:
            return None
        last = await self._open_session(write)
        if last is not None and not write.overtaken and not self._has_gone_idle(last, write.now):
            if not await self.recorder.extend(last, write.now, write.reached, write.page_views):
                return None
            return await self._still_open(last, write)

        # An open session the write does not extend still takes its Page Views, without
        # its row being rewritten: it went idle, or the write that overtook this one
        # may be updating it. The session begun after an idle gap starts with none.
        unclaimed = write.page_views
        if last is not None:
            await self.recorder.add_page_views(last, unclaimed)
            unclaimed = []
        if write.overtaken or write.reached is None:
            self.recorder.drop_page_views(write.book_id, unclaimed, reason="no_session")
            return None
        session = await self.recorder.begin(
            book_id=write.book_id,
            user_id=write.user_id,
            device_id=WEB_READER_DEVICE_ID,
            at=write.now,
            stop=write.reached,
            page_views=unclaimed,
        )
        return await self._still_open(session, write)

    async def _open_session(self, write: OpenSessionWrite) -> ReadingSession | None:
        """The session the stored position still points at, if it has not been deleted."""
        if write.open_session is None:
            return None
        return await self.recorder.resume(write.open_session, write.user_id)

    async def _still_open(
        self, session: ReadingSession, write: OpenSessionWrite
    ) -> ReadingSessionId | None:
        if write.closing:
            await self.recorder.end(session)
            return None
        return session.id

    def _has_gone_idle(self, session: ReadingSession, now: datetime) -> bool:
        """Whether nothing has been heard for long enough that this is a new session.

        Measured from the session's own end rather than from the stored position, so a
        session is judged on when it was really last extended.
        """
        return now - as_aware(session.end_time) > self.idle_gap
