"""Use case for granting Analytics Consent."""

from src.application.analytics.protocols.analytics_consent_repository import (
    AnalyticsConsentRepositoryProtocol,
)
from src.domain.analytics.entities.analytics_consent import AnalyticsConsent
from src.domain.common.value_objects import UserId


class GrantAnalyticsConsentUseCase:
    """Grant the User's Analytics Consent, keeping the time it was first granted."""

    def __init__(self, analytics_consent_repository: AnalyticsConsentRepositoryProtocol) -> None:
        self.analytics_consent_repository = analytics_consent_repository

    async def grant(self, user_id: UserId) -> AnalyticsConsent:
        return await self.analytics_consent_repository.add(AnalyticsConsent.grant(user_id))
