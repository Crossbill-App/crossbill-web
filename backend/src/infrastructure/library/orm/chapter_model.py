"""SQLAlchemy ORM model for chapters."""

from datetime import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base
from src.domain.common.value_objects.character_offset import CharacterOffset
from src.infrastructure.common.character_offset_type import CharacterOffsetType

if TYPE_CHECKING:
    from src.infrastructure.library.orm.book_model import Book
    from src.infrastructure.reading.orm.chapter_digest_model import (
        ChapterDigest,
    )
    from src.infrastructure.reading.orm.highlight_model import Highlight


class Chapter(Base):
    """Chapter model: one row per entry of a book's table of contents."""

    __tablename__ = "chapters"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=False
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("chapters.id", ondelete="CASCADE"), index=True, nullable=True
    )
    name: Mapped[str] = mapped_column(String(500), nullable=False)
    chapter_number: Mapped[int] = mapped_column(nullable=False, index=True)
    start_xpoint: Mapped[str] = mapped_column(Text, nullable=False)
    end_xpoint: Mapped[str | None] = mapped_column(Text, nullable=True)
    start_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    end_offset: Mapped[CharacterOffset] = mapped_column(CharacterOffsetType, nullable=False)
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    # Relationships
    book: Mapped["Book"] = relationship(back_populates="chapters")
    highlights: Mapped[list["Highlight"]] = relationship(back_populates="chapter")
    digest: Mapped["ChapterDigest | None"] = relationship(
        back_populates="chapter", uselist=False, cascade="all, delete-orphan"
    )
    # Self-referential relationship for hierarchical chapters
    parent: Mapped["Chapter | None"] = relationship(
        "Chapter", remote_side="Chapter.id", back_populates="children"
    )
    children: Mapped[list["Chapter"]] = relationship(
        "Chapter", back_populates="parent", cascade="all, delete-orphan"
    )

    # A chapter's position in the table of contents is its identity within the book.
    __table_args__ = (
        UniqueConstraint("book_id", "chapter_number", name="uq_chapters_book_number"),
        CheckConstraint("chapter_number >= 1", name="ck_chapters_number_positive"),
        CheckConstraint(
            "(start_offset IS NULL) = (end_offset IS NULL)", name="ck_chapters_offsets_paired"
        ),
        CheckConstraint("start_offset <= end_offset", name="ck_chapters_offsets_ordered"),
    )

    def __repr__(self) -> str:
        """String representation of Chapter."""
        return f"<Chapter(id={self.id}, name='{self.name}', book_id={self.book_id})>"
