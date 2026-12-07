"""SQLAlchemy ORM model for book reflections."""

from datetime import datetime as dt

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base


class BookReflection(Base):
    """A reader's analytical-reading answers about a book (one per book)."""

    __tablename__ = "book_reflections"
    __table_args__ = (UniqueConstraint("book_id", name="uq_book_reflections_book_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    book_id: Mapped[int] = mapped_column(ForeignKey("books.id", ondelete="CASCADE"), nullable=False)
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    def __repr__(self) -> str:
        """String representation of BookReflection."""
        return f"<BookReflection(id={self.id}, book_id={self.book_id})>"
