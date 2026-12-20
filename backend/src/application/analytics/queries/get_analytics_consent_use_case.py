"""Use case for reading a User's Analytics Consent."""

from src.application.analytics.protocols.analytics_consent_repository import (
    AnalyticsConsentRepositoryProtocol,
)
from src.domain.analytics.entities.analytics_consent import AnalyticsConsent
from src.domain.common.value_objects import UserId


class GetAnalyticsConsentUseCase:
    """Return the User's Analytics Consent, or None when they have not granted it."""

    def __init__(self, analytics_consent_repository: AnalyticsConsentRepositoryProtocol) -> None:
        self.analytics_consent_repository = analytics_consent_repository

    async def get_consent(self, user_id: UserId) -> AnalyticsConsent | None:
        return await self.analytics_consent_repository.find(user_id)
