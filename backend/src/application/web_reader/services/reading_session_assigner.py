"""Which Reading Session each Page View the Web Reader sends is assigned to."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.reading.services.reading_session_recorder import ReadingSessionRecorder
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.value_objects.page_view import PageView, PageViewRefusal

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class Assignment:
    extending: tuple[PageView, ...]
    new_sessions: tuple[tuple[PageView, ...], ...]
    late: tuple[PageView, ...]


def assign(
    latest: ReadingSession | None, page_views: Sequence[PageView], idle_gap: timedelta
) -> Assignment:
    """Give each Page View, in the order shown, to the session its time puts it in.

    One shown before the latest session started is late, and is assigned to none: a
    session begun since stands between it and any session it could extend. One shown
    within the idle gap after the session before it ended extends that session; any
    other begins one.
    """
    extending: list[PageView] = []
    new_sessions: list[list[PageView]] = []
    late: list[PageView] = []
    session_end: datetime | None = as_aware(latest.end_time) if latest else None
    current = extending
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
        extending=tuple(extending),
        new_sessions=tuple(tuple(group) for group in new_sessions),
        late=tuple(late),
    )


class ReadingSessionAssigner:
    """Gives the Web Reader's Page Views to Reading Sessions, beginning them as needed."""

    def __init__(self, recorder: ReadingSessionRecorder, idle_gap: timedelta) -> None:
        self.recorder = recorder
        self.idle_gap = idle_gap

    async def assign_page_views(
        self,
        book_id: BookId,
        user_id: UserId,
        page_views: Sequence[PageView],
    ) -> None:
        if not page_views:
            return
        latest = await self.recorder.find_latest(book_id, user_id, WEB_READER_DEVICE_ID)
        assignment = assign(latest, page_views, self.idle_gap)
        for page_view in assignment.late:
            logger.warning(
                "refusing_page_view",
                book_id=book_id.value,
                reason=PageViewRefusal.LATE,
                shown_at=page_view.shown_at,
            )
        if latest is not None and assignment.extending:
            await self.recorder.extend(latest, assignment.extending)
        for group in assignment.new_sessions:
            await self.recorder.begin(book_id, user_id, WEB_READER_DEVICE_ID, group)
