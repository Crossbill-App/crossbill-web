"""SQLAlchemy ORM model for highlights."""

from datetime import datetime as dt
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base
from src.domain.reading.entities.highlight import DEFAULT_COLOR, DEFAULT_DRAWING_STYLE
from src.infrastructure.common.json_type import jsonb_type
from src.infrastructure.reading.orm.associations import (
    highlight_tags,
    reading_session_highlights,
)
from src.infrastructure.reading.orm.span_columns import SpanColumns

if TYPE_CHECKING:
    from src.infrastructure.identity.orm.user_model import User
    from src.infrastructure.learning.orm.flashcard_model import Flashcard
    from src.infrastructure.library.orm.book_model import Book
    from src.infrastructure.library.orm.chapter_model import Chapter
    from src.infrastructure.reading.orm.bookmark_model import Bookmark
    from src.infrastructure.reading.orm.highlight_style_model import HighlightStyle
    from src.infrastructure.reading.orm.reading_session_model import ReadingSession
    from src.infrastructure.tagging.orm.tag_model import Tag


class Highlight(SpanColumns, Base):
    """Highlight model for storing KOReader highlights."""

    __tablename__ = "highlights"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False
    )
    chapter_id: Mapped[int | None] = mapped_column(
        ForeignKey("chapters.id", ondelete="SET NULL"), index=True, nullable=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    # Null when the highlight's range has no single Locator.
    locator: Mapped[dict[str, Any] | None] = mapped_column(
        jsonb_type(),
        nullable=True,
    )
    highlight_style_id: Mapped[int | None] = mapped_column(
        ForeignKey("highlight_styles.id", ondelete="SET NULL"), index=True, nullable=True
    )
    color: Mapped[str] = mapped_column(String(50), nullable=False, server_default=DEFAULT_COLOR)
    drawing_style: Mapped[str] = mapped_column(
        String(50), nullable=False, server_default=DEFAULT_DRAWING_STYLE
    )
    # The e-reader's own wall clock, with no offset to attach it to an instant.
    datetime: Mapped[dt] = mapped_column(DateTime(timezone=False), nullable=False)
    koreader_updated_at: Mapped[dt | None] = mapped_column(
        DateTime(timezone=False), nullable=True
    )  # Device-side time of the last edit on the device
    koreader_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    origin_device_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    content_hash: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True
    )  # SHA-256 hash for deduplication
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    deleted_at: Mapped[dt | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    removed_from_devices_at: Mapped[dt | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    text_search_vector: Mapped[str | None] = mapped_column(
        Text().with_variant(TSVECTOR, "postgresql"), nullable=True
    )

    # Relationships
    user: Mapped["User"] = relationship(back_populates="highlights")
    book: Mapped["Book"] = relationship(back_populates="highlights")
    chapter: Mapped["Chapter | None"] = relationship(back_populates="highlights")
    highlight_style_rel: Mapped["HighlightStyle | None"] = relationship(back_populates="highlights")
    tags: Mapped[list["Tag"]] = relationship(
        secondary=highlight_tags, back_populates="highlights", lazy="selectin"
    )
    bookmarks: Mapped[list["Bookmark"]] = relationship(
        back_populates="highlight", cascade="all, delete-orphan"
    )
    flashcards: Mapped[list["Flashcard"]] = relationship(
        back_populates="highlight", cascade="all, delete-orphan"
    )
    reading_sessions: Mapped[list["ReadingSession"]] = relationship(
        secondary=reading_session_highlights, back_populates="highlights", lazy="selectin"
    )

    # Unique constraint for deduplication: same content hash within same book
    __table_args__ = (
        UniqueConstraint("user_id", "book_id", "content_hash", name="uq_highlight_content_hash"),
        CheckConstraint(
            "start_xpoint <> '' AND end_xpoint <> ''", name="ck_highlights_xpoints_present"
        ),
        CheckConstraint("start_offset <= end_offset", name="ck_highlights_offsets_ordered"),
        Index(
            "ix_highlights_user_id_datetime",
            "user_id",
            "datetime",
            postgresql_ops={"datetime": "DESC"},
        ),
        Index("ix_highlights_text_search_vector", "text_search_vector", postgresql_using="gin"),
    )

    def __repr__(self) -> str:
        """String representation of Highlight."""
        return f"<Highlight(id={self.id}, text='{self.text[:50]}...', book_id={self.book_id})>"
