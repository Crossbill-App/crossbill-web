"""Which Reading Session each Page View the Web Reader reports joins."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.services.page_view_placement import PageViewDrop
from src.application.reading.services.reading_session_recorder import ReadingSessionRecorder
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Assignment:
    joining: tuple[PageView, ...]
    new_sessions: tuple[tuple[PageView, ...], ...]
    late: tuple[PageView, ...]


def assign(
    latest: ReadingSession | None, page_views: Sequence[PageView], idle_gap: timedelta
) -> Assignment:
    """Give each Page View, in the order shown, to the session its time puts it in.

    One shown before the latest session started is late, and joins nothing: a session
    begun since stands between it and any session it could join. One shown within the
    idle gap after the session before it ended joins that session; any other begins one.
    """
    joining: list[PageView] = []
    new_sessions: list[list[PageView]] = []
    late: list[PageView] = []
    session_end: datetime | None = as_aware(latest.end_time) if latest else None
    current = joining
    for page_view in sorted(page_views, key=lambda page_view: page_view.shown_at):
        if latest is not None and page_view.shown_at < as_aware(latest.start_time):
            late.append(page_view)
            continue
        if session_end is None or page_view.shown_at - session_end > idle_gap:
            current = []
            new_sessions.append(current)
            session_end = page_view.ended_at
        else:
            session_end = max(session_end, page_view.ended_at)
        current.append(page_view)
    return Assignment(
        joining=tuple(joining),
        new_sessions=tuple(tuple(group) for group in new_sessions),
        late=tuple(late),
    )


class SessionAssigner:
    """Gives the Web Reader's Page Views to Reading Sessions, beginning them as needed."""

    def __init__(self, recorder: ReadingSessionRecorder, idle_gap: timedelta) -> None:
        self.recorder = recorder
        self.idle_gap = idle_gap

    async def assign_page_views(
        self,
        book_id: BookId,
        user_id: UserId,
        book_locations: BookLocations,
        page_views: Sequence[PageView],
    ) -> None:
        if not page_views:
            return
        latest = await self.recorder.find_latest_session(book_id, user_id, WEB_READER_DEVICE_ID)
        assignment = assign(latest, page_views, self.idle_gap)
        for page_view in assignment.late:
            logger.warning(
                "dropping_page_view",
                book_id=book_id.value,
                reason=PageViewDrop.LATE,
                shown_at=page_view.shown_at,
            )
        if latest is not None and assignment.joining:
            await self.recorder.add_page_views(latest, book_locations, assignment.joining)
        for group in assignment.new_sessions:
            await self.recorder.begin_session(
                book_id, user_id, WEB_READER_DEVICE_ID, book_locations, group
            )
