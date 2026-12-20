"""Use case for withdrawing Analytics Consent."""

from src.application.analytics.protocols.analytics_consent_repository import (
    AnalyticsConsentRepositoryProtocol,
)
from src.domain.common.value_objects import UserId


class WithdrawAnalyticsConsentUseCase:
    """Withdraw the User's Analytics Consent."""

    def __init__(self, analytics_consent_repository: AnalyticsConsentRepositoryProtocol) -> None:
        self.analytics_consent_repository = analytics_consent_repository

    async def withdraw(self, user_id: UserId) -> None:
        await self.analytics_consent_repository.delete(user_id)
