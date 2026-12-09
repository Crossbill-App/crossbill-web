"""SQLAlchemy ORM model for highlight labels."""

from datetime import datetime as dt

from sqlalchemy import DateTime, ForeignKey, Index, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base

_IN_A_BOOK = text("book_id IS NOT NULL")
_GLOBAL = text("book_id IS NULL")


class HighlightLabel(Base):
    """The name a reader gave one highlight colour, in one book or -- with no book -- globally."""

    __tablename__ = "highlight_labels"
    # Two partial indexes because a plain unique constraint treats NULLs as
    # distinct, which would let a reader hold several global labels for one colour.
    __table_args__ = (
        Index(
            "uq_highlight_labels_book",
            "user_id",
            "book_id",
            "color",
            unique=True,
            postgresql_where=_IN_A_BOOK,
            sqlite_where=_IN_A_BOOK,
        ),
        Index(
            "uq_highlight_labels_global",
            "user_id",
            "color",
            unique=True,
            postgresql_where=_GLOBAL,
            sqlite_where=_GLOBAL,
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    book_id: Mapped[int | None] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), index=True, nullable=True
    )
    color: Mapped[str] = mapped_column(String(50), nullable=False)
    label: Mapped[str] = mapped_column(String(255), nullable=False)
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
        """String representation of HighlightLabel."""
        return (
            f"<HighlightLabel(id={self.id}, user_id={self.user_id}, book_id={self.book_id}, "
            f"color='{self.color}', label='{self.label}')>"
        )
