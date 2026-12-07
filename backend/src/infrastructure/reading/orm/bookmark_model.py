"""SQLAlchemy ORM model for bookmarks."""

from datetime import datetime as dt
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.database import Base

if TYPE_CHECKING:
    from src.infrastructure.reading.orm.highlight_model import Highlight


class Bookmark(Base):
    """A highlight saved into a book's index so the user can jump back to it."""

    __tablename__ = "bookmarks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    highlight_id: Mapped[int] = mapped_column(
        ForeignKey("highlights.id", ondelete="CASCADE"), index=True, unique=True, nullable=False
    )
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    highlight: Mapped["Highlight"] = relationship(back_populates="bookmarks")

    def __repr__(self) -> str:
        """String representation of Bookmark."""
        return f"<Bookmark(id={self.id}, highlight_id={self.highlight_id})>"
