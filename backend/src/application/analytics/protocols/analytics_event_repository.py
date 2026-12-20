"""Protocol for the AnalyticsEvent repository."""

from typing import Protocol

from src.domain.analytics.entities.analytics_event import AnalyticsEvent


class AnalyticsEventRepositoryProtocol(Protocol):
    """Stored Analytics Events; every write commits."""

    async def add(self, event: AnalyticsEvent) -> None:
        """Store the event."""
        ...
