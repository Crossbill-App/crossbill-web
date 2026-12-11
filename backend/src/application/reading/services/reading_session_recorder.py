"""Recording Reading Sessions from every reader through one set of rules."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.protocols.reading_session_store import ReadingSessionStoreProtocol
from src.application.reading.services.page_view_placement import ReportedPageView
from src.domain.common.value_objects import BookId, UserId


@dataclass(frozen=True)
class ReportedSession:
    """A whole session as a reader reports it, before anything is placed."""

    start_time: datetime
    end_time: datetime
    device_id: str
    page_views: Sequence[ReportedPageView]


@dataclass(frozen=True)
class RecordedSessions:
    created: int
    duplicates: int
    refused: int


class ReadingSessionRecorder:
    """Places a session's Page Views, keeps or refuses it, and stores what it keeps.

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
