"""SQLAlchemy ORM model for reading sessions."""

from datetime import datetime as dt
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB as PG_JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from src.database import Base
from src.domain.common.value_objects.character_offset import CharacterOffset
from src.infrastructure.common.character_offset_type import CharacterOffsetType
from src.infrastructure.reading.orm.associations import reading_session_highlights

if TYPE_CHECKING:
    from src.infrastructure.identity.orm.user_model import User
    from src.infrastructure.library.orm.book_model import Book
    from src.infrastructure.reading.orm.highlight_model import Highlight


class ReadingSession(Base):
    """ReadingSession model for tracking reading sessions from both readers."""

    __tablename__ = "reading_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False
    )
    start_time: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    end_time: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False)
    # Where the reader stopped.
    end_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    end_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    end_locator: Mapped[dict[str, Any]] = mapped_column(
        JSON(none_as_null=True).with_variant(PG_JSONB(none_as_null=True), "postgresql"),
        nullable=False,
    )
    device_id: Mapped[str] = mapped_column(String(100), nullable=False)
    content_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # SHA-256 hash for deduplication
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    user: Mapped["User"] = relationship(back_populates="reading_sessions")
    book: Mapped["Book"] = relationship(back_populates="reading_sessions")
    highlights: Mapped[list["Highlight"]] = relationship(
        secondary=reading_session_highlights, back_populates="reading_sessions", lazy="selectin"
    )

    # Unique constraint for deduplication: same content hash for same user
    __table_args__ = (
        UniqueConstraint("user_id", "content_hash", name="uq_reading_session_content_hash"),
    )

    def __repr__(self) -> str:
        """String representation of ReadingSession."""
        return (
            f"<ReadingSession(id={self.id}, book_id={self.book_id}, start_time={self.start_time})>"
        )
