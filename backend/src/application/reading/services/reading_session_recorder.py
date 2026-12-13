"""Recording Reading Sessions from every reader through one set of rules."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.reading.protocols.reading_session_store import ReadingSessionStoreProtocol
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.entities.reading_session import ReadingSession, ReadingSessionRefusal
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class PlacedReadingSession:
    """A whole Reading Session a reader sent, with its Page Views placed in the book."""

    start_time: datetime
    end_time: datetime
    device_id: str
    page_views: Sequence[PageView]


@dataclass(frozen=True)
class RecordedReadingSessions:
    created: int
    duplicates: int
    refused: int


class ReadingSessionRecorder:
    """Keeps or refuses a Reading Session, and stores what it keeps.

    Nothing here commits: the calling use case does.
    """

    def __init__(self, store: ReadingSessionStoreProtocol, minimum_reading_time: timedelta) -> None:
        self.store = store
        self.minimum_reading_time = minimum_reading_time

    async def record(
        self,
        book_id: BookId,
        user_id: UserId,
        reading_sessions: Sequence[PlacedReadingSession],
    ) -> RecordedReadingSessions:
        """Store the Reading Sessions worth keeping, each logged with its reason when refused.

        A Reading Session whose content hash is already stored counts as a duplicate.
        """
        kept = [
            reading_session
            for placed in reading_sessions
            if (reading_session := self._kept(placed, book_id, user_id)) is not None
        ]
        created = await self.store.create_reading_sessions(user_id, kept)
        return RecordedReadingSessions(
            created=created,
            duplicates=len(kept) - created,
            refused=len(reading_sessions) - len(kept),
        )

    async def find_latest(
        self, book_id: BookId, user_id: UserId, device_id: str
    ) -> ReadingSession | None:
        """The Reading Session of the reader, book and device that started last."""
        return await self.store.find_latest(book_id, user_id, device_id)

    async def begin(
        self,
        book_id: BookId,
        user_id: UserId,
        device_id: str,
        page_views: Sequence[PageView],
    ) -> None:
        """Store a new Reading Session begun from its first Page Views.

        No minimum applies: a Reading Session still being extended is stored however short
        it is so far.
        """
        reading_session = ReadingSession.begin(
            user_id=user_id, book_id=book_id, device_id=device_id, page_views=page_views
        )
        await self.store.insert(reading_session)

    async def extend(
        self,
        reading_session: ReadingSession,
        page_views: Sequence[PageView],
    ) -> None:
        """Extend a stored Reading Session by Page Views shown since it started."""
        reading_session.extend(page_views)
        await self.store.update(reading_session)

    def _kept(
        self,
        placed: PlacedReadingSession,
        book_id: BookId,
        user_id: UserId,
    ) -> ReadingSession | None:
        """The Reading Session to store, or ``None`` when it is refused."""
        reading_session = ReadingSession.create(
            user_id=user_id,
            book_id=book_id,
            start_time=placed.start_time,
            end_time=placed.end_time,
            device_id=placed.device_id,
            page_views=placed.page_views,
            minimum_reading_time=self.minimum_reading_time,
        )
        if isinstance(reading_session, ReadingSessionRefusal):
            self._log_refused(placed, reading_session)
            return None
        return reading_session

    def _log_refused(self, placed: PlacedReadingSession, reason: ReadingSessionRefusal) -> None:
        logger.info(
            "refusing_reading_session",
            reason=reason,
            start_time=placed.start_time,
            end_time=placed.end_time,
            device_id=placed.device_id,
        )
