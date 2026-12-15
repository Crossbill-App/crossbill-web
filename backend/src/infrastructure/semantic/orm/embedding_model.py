"""SQLAlchemy ORM model for content embeddings."""

from datetime import datetime as dt

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import InstrumentedAttribute, Mapped, mapped_column

from src.application.semantic.content_type import ContentType
from src.database import Base
from src.infrastructure.common.json_type import json_type
from src.infrastructure.semantic.dimensions import EMBEDDING_DIMENSIONS


class Embedding(Base):
    """A dense vector for one content unit, keyed by that content unit's own foreign key.

    The ``vector`` column only exists on Postgres (pgvector); the test suite runs
    on SQLite, which has no such type, so it degrades to JSON there — the same
    dialect-conditional pattern the highlight ``TSVECTOR`` column uses.

    Everything the migration creates is mirrored here so ``autogenerate`` reports
    no diff, with one deliberate exception: the HNSW index. Declaring it would
    make ``create_all`` try to build an HNSW index on SQLite, which cannot, so it
    stays migration-only and ``autogenerate`` will always offer to drop it.
    """

    __tablename__ = "embeddings"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    # The content key: exactly one is set, and which one says what the row
    # embeds. Each cascades, so deleting the content unit deletes its embedding.
    note_id: Mapped[int | None] = mapped_column(
        ForeignKey("notes.id", ondelete="CASCADE"), nullable=True
    )
    highlight_id: Mapped[int | None] = mapped_column(
        ForeignKey("highlights.id", ondelete="CASCADE"), nullable=True
    )
    digest_id: Mapped[int | None] = mapped_column(
        ForeignKey("chapter_digests.id", ondelete="CASCADE"), nullable=True
    )
    # SET NULL, not CASCADE: book_id is a scoping hint, not identity. A note can
    # outlive the book it was linked to, so deleting that book must clear the
    # scope rather than drop a live note's embedding. Content that genuinely
    # dies with the book is cascaded by the typed FKs above.
    book_id: Mapped[int | None] = mapped_column(
        ForeignKey("books.id", ondelete="SET NULL"), index=True, nullable=True
    )
    embedding: Mapped[list[float]] = mapped_column(
        json_type().with_variant(Vector(EMBEDDING_DIMENSIONS), "postgresql"), nullable=False
    )
    model_name: Mapped[str] = mapped_column(String, nullable=False)
    model_version: Mapped[str] = mapped_column(String, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[dt] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    __table_args__ = (
        CheckConstraint(
            "(note_id IS NOT NULL AND highlight_id IS NULL AND digest_id IS NULL) OR "
            "(note_id IS NULL AND highlight_id IS NOT NULL AND digest_id IS NULL) OR "
            "(note_id IS NULL AND highlight_id IS NULL AND digest_id IS NOT NULL)",
            name="ck_embeddings_one_content_key",
        ),
        # Partial, as the migration creates them. index=True on the columns would
        # build a non-partial index of the same name, which autogenerate reports.
        *(
            Index(
                f"ix_embeddings_{column}",
                column,
                unique=True,
                postgresql_where=text(f"{column} IS NOT NULL"),
                sqlite_where=text(f"{column} IS NOT NULL"),
            )
            for column in ("note_id", "highlight_id", "digest_id")
        ),
    )

    def __repr__(self) -> str:
        """String representation of Embedding."""
        return (
            f"<Embedding(note_id={self.note_id}, highlight_id={self.highlight_id}, "
            f"digest_id={self.digest_id}, model={self.model_name}@{self.model_version})>"
        )


#: The column that keys each content type's embeddings.
CONTENT_KEYS: dict[ContentType, InstrumentedAttribute[int | None]] = {
    ContentType.NOTE: Embedding.note_id,
    ContentType.HIGHLIGHT: Embedding.highlight_id,
    ContentType.DIGEST: Embedding.digest_id,
}
