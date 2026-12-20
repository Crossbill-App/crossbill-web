"""Repository for Analytics Events."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.analytics.entities.analytics_event import AnalyticsEvent
from src.infrastructure.analytics.orm.analytics_event_model import (
    AnalyticsEvent as AnalyticsEventORM,
)


class AnalyticsEventRepository:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def add(self, event: AnalyticsEvent) -> None:
        self.db.add(
            AnalyticsEventORM(
                user_id=event.user_id.value,
                name=event.name,
                received_at=event.received_at,
                form_factor=event.form_factor.value,
                viewport_width=event.viewport.width,
                viewport_height=event.viewport.height,
                user_agent=event.user_agent,
                book_id=event.book_id.value if event.book_id is not None else None,
                chapter_id=event.chapter_id.value if event.chapter_id is not None else None,
                payload=dict(event.payload),
            )
        )
        await self.db.commit()
