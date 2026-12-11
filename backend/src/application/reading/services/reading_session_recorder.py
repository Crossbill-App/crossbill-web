"""Recording Reading Sessions from every reader through one set of rules."""

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta

import structlog

from src.application.library.locations import Locator
from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.protocols.reading_session_store import ReadingSessionStoreProtocol
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.entities.reading_session import ReadingSession, Refusal
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class ReportedSession:
    """A whole session as a reader reports it, with its Page Views already placed."""

    start_time: datetime
    end_time: datetime
    device_id: str
    page_views: Sequence[PageView]


@dataclass(frozen=True)
class RecordedSessions:
    created: int
    duplicates: int
    refused: int


class ReadingSessionRecorder:
    """Keeps or refuses a session, and stores what it keeps.

    Nothing here commits: the calling use case does.
    """

    def __init__(self, store: ReadingSessionStoreProtocol, minimum_reading_time: timedelta) -> None:
        self.store = store
        self.minimum_reading_time = minimum_reading_time

    async def record_sessions(
        self,
        book_id: BookId,
        user_id: UserId,
        book_locations: BookLocations,
        sessions: Sequence[ReportedSession],
    ) -> RecordedSessions:
        """Store the sessions worth keeping, each logged with its reason when refused.

        A session whose content hash is already stored counts as a duplicate.
        """
        kept = await asyncio.to_thread(
            lambda: [
                session_and_stop
                for reported in sessions
                if (session_and_stop := self._kept(reported, user_id, book_id, book_locations))
                is not None
            ]
        )
        created = await self.store.create_sessions(user_id, kept)
        return RecordedSessions(
            created=created,
            duplicates=len(kept) - created,
            refused=len(sessions) - len(kept),
        )

    async def find_latest_session(
        self, book_id: BookId, user_id: UserId, device_id: str
    ) -> ReadingSession | None:
        """The session of the reader, book and device that started last."""
        return await self.store.find_latest(book_id, user_id, device_id)

    async def begin_session(
        self,
        book_id: BookId,
        user_id: UserId,
        device_id: str,
        book_locations: BookLocations,
        page_views: Sequence[PageView],
    ) -> ReadingSession:
        """Store a new session grown from its first Page Views, and return it with its id.

        No minimum applies: a growing session is stored however short it is so far.
        """
        session = ReadingSession.from_page_views(
            user_id=user_id, book_id=book_id, device_id=device_id, page_views=page_views
        )
        session_id = await self.store.insert(session, _locator_of(book_locations, session))
        return replace(session, id=session_id)

    async def add_page_views(
        self,
        session: ReadingSession,
        book_locations: BookLocations,
        page_views: Sequence[PageView],
    ) -> None:
        """Grow a stored session by Page Views shown since it started."""
        session.add_page_views(page_views)
        await self.store.update(session, _locator_of(book_locations, session))

    def _kept(
        self,
        reported: ReportedSession,
        user_id: UserId,
        book_id: BookId,
        book_locations: BookLocations,
    ) -> tuple[ReadingSession, Locator] | None:
        """The session to store with the Locator of where it stopped, or ``None`` when it
        is refused."""
        # Checked here too, though create refuses it, so the log names the right reason.
        if not reported.page_views:
            self._log_refused(reported, Refusal.NO_PAGE_VIEW)
            return None
        try:
            session = ReadingSession.create(
                user_id=user_id,
                book_id=book_id,
                start_time=reported.start_time,
                end_time=reported.end_time,
                device_id=reported.device_id,
                page_views=reported.page_views,
            )
        except DomainError:
            self._log_refused(reported, Refusal.END_BEFORE_START)
            return None
        if (refusal := session.refusal(self.minimum_reading_time)) is not None:
            self._log_refused(reported, refusal)
            return None
        return session, _locator_of(book_locations, session)

    def _log_refused(self, reported: ReportedSession, reason: Refusal) -> None:
        logger.info(
            "refusing_reading_session",
            reason=reason,
            start_time=reported.start_time,
            end_time=reported.end_time,
            device_id=reported.device_id,
        )


def _locator_of(book_locations: BookLocations, session: ReadingSession) -> Locator:
    """The Locator of where the session stopped."""
    caret = book_locations.caret_at(session.stopped_at.xpoint)
    if caret is None:
        # Unreachable: the resolve that placed the Page View placed this xpoint.
        raise ValueError(
            f"A placed Page View starts where the book has no place: {session.stopped_at.xpoint}"
        )
    return caret.locator
