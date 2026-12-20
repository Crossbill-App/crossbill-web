"""AnalyticsConsent: a User's permission to record what they do in the web app."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from src.domain.common.value_objects import UserId


@dataclass(frozen=True)
class AnalyticsConsent:
    """Granted Analytics Consent; a User who has not granted it has none."""

    user_id: UserId
    granted_at: datetime

    @classmethod
    def grant(cls, user_id: UserId) -> AnalyticsConsent:
        """Consent the User grants now."""
        return cls(user_id=user_id, granted_at=datetime.now(UTC))
