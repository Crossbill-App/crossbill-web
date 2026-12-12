"""Recording Reading Sessions from every reader through one set of rules."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.reading.protocols.reading_session_store import ReadingSessionStoreProtocol
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.entities.reading_session import (
    ReadingSession,
    ReadingSessionRefusal,
)
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class PlacedSession:
    """A whole session a reader sent, with its Page Views placed in the book."""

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
        sessions: Sequence[PlacedSession],
    ) -> RecordedSessions:
        """Store the sessions worth keeping, each logged with its reason when refused.

        A session whose content hash is already stored counts as a duplicate.
        """
        kept = [
            session
            for placed in sessions
            if (session := self._kept(placed, book_id, user_id)) is not None
        ]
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
        page_views: Sequence[PageView],
    ) -> None:
        """Store a new session grown from its first Page Views.

        No minimum applies: a growing session is stored however short it is so far.
        """
        session = ReadingSession.from_page_views(
            user_id=user_id, book_id=book_id, device_id=device_id, page_views=page_views
        )
        await self.store.insert(session)

    async def add_page_views(
        self,
        session: ReadingSession,
        page_views: Sequence[PageView],
    ) -> None:
        """Grow a stored session by Page Views shown since it started."""
        session.add_page_views(page_views)
        await self.store.update(session)

    def _kept(
        self,
        placed: PlacedSession,
        book_id: BookId,
        user_id: UserId,
    ) -> ReadingSession | None:
        """The session to store, or ``None`` when it is refused."""
        # Checked here too, though create refuses it, so the log names the right reason.
        if not placed.page_views:
            self._log_refused(placed, ReadingSessionRefusal.NO_PAGE_VIEW)
            return None
        try:
            session = ReadingSession.create(
                user_id=user_id,
                book_id=book_id,
                start_time=placed.start_time,
                end_time=placed.end_time,
                device_id=placed.device_id,
                page_views=placed.page_views,
            )
        except DomainError:
            self._log_refused(placed, ReadingSessionRefusal.END_BEFORE_START)
            return None
        if (refusal := session.refusal(self.minimum_reading_time)) is not None:
            self._log_refused(placed, refusal)
            return None
        return session

    def _log_refused(self, placed: PlacedSession, reason: ReadingSessionRefusal) -> None:
        logger.info(
            "refusing_reading_session",
            reason=reason,
            start_time=placed.start_time,
            end_time=placed.end_time,
            device_id=placed.device_id,
        )
