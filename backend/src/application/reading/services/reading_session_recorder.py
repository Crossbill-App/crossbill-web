"""Recording Reading Sessions from every reader through one set of rules."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.protocols.reading_session_store import ReadingSessionStoreProtocol
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.value_objects.page_view import PageView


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
        raise NotImplementedError
