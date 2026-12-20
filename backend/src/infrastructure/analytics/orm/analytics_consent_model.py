"""SQLAlchemy ORM model for Analytics Consent."""

from datetime import datetime as dt

from sqlalchemy import DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class AnalyticsConsent(Base):
    """One row per User who has granted Analytics Consent."""

    __tablename__ = "analytics_consents"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    granted_at: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False)
