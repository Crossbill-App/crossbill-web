"""SQLAlchemy ORM models for chapter digests and their questions."""

from datetime import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base
from src.infrastructure.common.json_type import jsonb_type

if TYPE_CHECKING:
    from src.infrastructure.library.orm.chapter_model import Chapter


class ChapterDigest(Base):
    """ORM model for a chapter digest."""

    __tablename__ = "chapter_digests"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_id: Mapped[int] = mapped_column(
        ForeignKey("chapters.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    keypoints: Mapped[list[str]] = mapped_column(jsonb_type(), nullable=False)
    generated_at: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False)
    ai_model: Mapped[str] = mapped_column(String(100), nullable=False)

    # Relationships
    chapter: Mapped["Chapter"] = relationship(back_populates="digest")
    questions: Mapped[list["ChapterDigestQuestion"]] = relationship(
        back_populates="chapter_digest",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="ChapterDigestQuestion.position",
        lazy="raise",
    )

    def __repr__(self) -> str:
        """String representation of ChapterDigest."""
        return f"<ChapterDigest(id={self.id}, chapter_id={self.chapter_id})>"


class ChapterDigestQuestion(Base):
    """ORM model for one of a chapter digest's questions, with its AI and user answers."""

    __tablename__ = "chapter_digest_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    chapter_digest_id: Mapped[int] = mapped_column(
        ForeignKey("chapter_digests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    user_answer: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    created_at: Mapped[dt] = mapped_column(DateTime(timezone=True), nullable=False)
    answered_at: Mapped[dt | None] = mapped_column(DateTime(timezone=True), nullable=True)

    chapter_digest: Mapped[ChapterDigest] = relationship(back_populates="questions")

    def __repr__(self) -> str:
        """String representation of ChapterDigestQuestion."""
        return f"<ChapterDigestQuestion(id={self.id}, chapter_digest_id={self.chapter_digest_id})>"
