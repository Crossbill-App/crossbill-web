"""Pydantic schemas for Analytics Consent."""

from datetime import datetime

from pydantic import BaseModel, Field


class AnalyticsConsentResponse(BaseModel):
    """The User's Analytics Consent."""

    granted_at: datetime | None = Field(
        ..., description="When the User granted consent, or null when they have not"
    )
