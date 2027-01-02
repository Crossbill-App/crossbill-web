"""SQLAlchemy ORM models for the Text Indexes of Books and their Chunks."""

from datetime import datetime as dt

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from src.database import Base
from src.infrastructure.common.json_type import json_type
from src.infrastructure.reading.orm.range_columns import RangeColumns
from src.infrastructure.semantic.dimensions import EMBEDDING_DIMENSIONS


class TextIndex(Base):
    """All Chunks of one Book, and what they were made with."""

    __tablename__ = "text_indexes"

    book_id: Mapped[int] = mapped_column(
        ForeignKey("books.id", ondelete="CASCADE"), primary_key=True
    )
    chunking_version: Mapped[int] = mapped_column(nullable=False)
    offsets_version: Mapped[int] = mapped_column(nullable=False)
    model_name: Mapped[str] = mapped_column(String, nullable=False)
    model_version: Mapped[str] = mapped_column(String, nullable=False)
    indexed_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class Chunk(RangeColumns, Base):
    """One Chunk with its Embedding. The vector is JSON on SQLite, as in ``embeddings``."""

    __tablename__ = "chunks"

    id: Mapped[int] = mapped_column(primary_key=True)
    book_id: Mapped[int] = mapped_column(
        ForeignKey("text_indexes.book_id", ondelete="CASCADE"), index=True, nullable=False
    )
    # A copy for the search to filter by, and no foreign key: the Text Index already
    # takes its Chunks with it when its User is deleted.
    user_id: Mapped[int] = mapped_column(nullable=False)
    # NULL for text before the first Chapter.
    chapter_id: Mapped[int | None] = mapped_column(
        ForeignKey("chapters.id", ondelete="CASCADE"), index=True, nullable=True
    )
    text: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        json_type().with_variant(Vector(EMBEDDING_DIMENSIONS), "postgresql"), nullable=False
    )

    __table_args__ = (
        Index("ix_chunks_user_id_book_id", "user_id", "book_id"),
        CheckConstraint("start_offset < end_offset", name="ck_chunks_offsets_ordered"),
    )
