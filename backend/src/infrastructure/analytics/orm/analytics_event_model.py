"""SQLAlchemy ORM model for Analytics Events."""

from datetime import datetime as dt
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base
from src.domain.analytics.entities.analytics_event import FormFactor
from src.infrastructure.common.json_type import jsonb_type


class AnalyticsEvent(Base):
    """One thing a User with Analytics Consent did in the web app."""

    __tablename__ = "analytics_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("analytics_consents.user_id", ondelete="CASCADE"), nullable=False
    )
    name: Mapped[str] = mapped_column(String(50), nullable=False)
    received_at: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False)
    form_factor: Mapped[str] = mapped_column(String(20), nullable=False)
    viewport_width: Mapped[int] = mapped_column(nullable=False)
    viewport_height: Mapped[int] = mapped_column(nullable=False)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    book_id: Mapped[int | None] = mapped_column(
        ForeignKey("books.id", ondelete="SET NULL"), index=True, nullable=True
    )
    chapter_id: Mapped[int | None] = mapped_column(
        ForeignKey("chapters.id", ondelete="SET NULL"), index=True, nullable=True
    )
    payload: Mapped[dict[str, Any]] = mapped_column(jsonb_type(), nullable=False)

    __table_args__ = (
        Index("ix_analytics_events_user_id_received_at", "user_id", "received_at"),
        CheckConstraint(
            "form_factor IN ({})".format(", ".join(f"'{kind}'" for kind in FormFactor)),
            name="ck_analytics_events_form_factor",
        ),
        CheckConstraint(
            "viewport_width > 0 AND viewport_height > 0",
            name="ck_analytics_events_viewport_positive",
        ),
    )
