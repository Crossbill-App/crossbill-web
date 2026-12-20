"""Repository for Analytics Consent."""

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.analytics.entities.analytics_consent import AnalyticsConsent
from src.domain.common.time import as_aware
from src.domain.common.value_objects import UserId
from src.infrastructure.analytics.orm.analytics_consent_model import (
    AnalyticsConsent as AnalyticsConsentORM,
)
from src.infrastructure.common.sql import dialect_insert


class AnalyticsConsentRepository:
    """Reads columns rather than ORM instances, so a withdrawn and regranted consent is never stale."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def find(self, user_id: UserId) -> AnalyticsConsent | None:
        granted_at = await self.db.scalar(
            select(AnalyticsConsentORM.granted_at).where(
                AnalyticsConsentORM.user_id == user_id.value
            )
        )
        if granted_at is None:
            return None
        return AnalyticsConsent(user_id=user_id, granted_at=as_aware(granted_at))

    async def add(self, consent: AnalyticsConsent) -> AnalyticsConsent:
        insert = dialect_insert(self.db, AnalyticsConsentORM).values(
            user_id=consent.user_id.value, granted_at=consent.granted_at
        )
        # The no-op update makes RETURNING yield the stored row when there is one.
        result = await self.db.execute(
            insert.on_conflict_do_update(
                index_elements=["user_id"], set_={"user_id": insert.excluded.user_id}
            ).returning(AnalyticsConsentORM.granted_at)
        )
        granted_at = result.scalar_one()
        await self.db.commit()
        return AnalyticsConsent(user_id=consent.user_id, granted_at=as_aware(granted_at))

    async def delete(self, user_id: UserId) -> None:
        await self.db.execute(
            delete(AnalyticsConsentORM).where(AnalyticsConsentORM.user_id == user_id.value)
        )
        await self.db.commit()
