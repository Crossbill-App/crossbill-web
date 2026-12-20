"""Protocol for the AnalyticsConsent repository."""

from typing import Protocol

from src.domain.analytics.entities.analytics_consent import AnalyticsConsent
from src.domain.common.value_objects import UserId


class AnalyticsConsentRepositoryProtocol(Protocol):
    """Each User's Analytics Consent; every write commits."""

    async def find(self, user_id: UserId) -> AnalyticsConsent | None:
        """The User's consent, or None when they have not granted it."""
        ...

    async def add(self, consent: AnalyticsConsent) -> AnalyticsConsent:
        """Store the consent unless the User has granted it already; return the stored one."""
        ...

    async def delete(self, user_id: UserId) -> None:
        """Remove the User's consent, if any."""
        ...
