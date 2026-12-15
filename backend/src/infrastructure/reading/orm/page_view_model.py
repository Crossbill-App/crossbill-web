"""SQLAlchemy ORM model for Page Views."""

from datetime import datetime as dt

from sqlalchemy import BigInteger, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base
from src.infrastructure.reading.orm.range_columns import RangeColumns


class PageView(RangeColumns, Base):
    """One page on screen during a reading session."""

    __tablename__ = "page_views"

    id: Mapped[int] = mapped_column(primary_key=True)
    reading_session_id: Mapped[int] = mapped_column(
        ForeignKey("reading_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    shown_at: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
