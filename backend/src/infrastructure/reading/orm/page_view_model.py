"""SQLAlchemy ORM model for Page Views."""

from datetime import datetime as dt

from sqlalchemy import BigInteger, DateTime, ForeignKey, Text
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base
from src.domain.common.value_objects.character_offset import CharacterOffset
from src.infrastructure.common.character_offset_type import CharacterOffsetType


class PageView(Base):
    """One page on screen during a reading session."""

    __tablename__ = "page_views"

    id: Mapped[int] = mapped_column(primary_key=True)
    reading_session_id: Mapped[int] = mapped_column(
        ForeignKey("reading_sessions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    start_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    end_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    start_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    end_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    shown_at: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_ms: Mapped[int] = mapped_column(BigInteger, nullable=False)
