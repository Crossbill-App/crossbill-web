"""Use case for recording an Analytics Event the web app sent."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from src.application.analytics.services.analytics_event_recorder import AnalyticsEventRecorder
from src.domain.analytics.entities.analytics_event import AnalyticsEvent, FormFactor, Viewport
from src.domain.common.value_objects import BookId, ChapterId, UserId


@dataclass(frozen=True)
class SentAnalyticsEvent:
    """An Analytics Event as one request carried it, with the request's User-Agent."""

    name: str
    form_factor: FormFactor
    viewport: Viewport
    user_agent: str | None
    book_id: BookId | None
    chapter_id: ChapterId | None
    payload: Mapping[str, object]


class RecordAnalyticsEventUseCase:
    """Record an Analytics Event at the time the server received it."""

    def __init__(self, analytics_event_recorder: AnalyticsEventRecorder) -> None:
        self.analytics_event_recorder = analytics_event_recorder

    async def record(self, user_id: UserId, sent: SentAnalyticsEvent) -> None:
        await self.analytics_event_recorder.record(
            AnalyticsEvent(
                user_id=user_id,
                name=sent.name,
                received_at=datetime.now(UTC),
                form_factor=sent.form_factor,
                viewport=sent.viewport,
                user_agent=sent.user_agent,
                book_id=sent.book_id,
                chapter_id=sent.chapter_id,
                payload=sent.payload,
            )
        )
