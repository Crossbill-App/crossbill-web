"""Association table holding a book reflection's notes: its answers and its linked notes."""

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Table,
    func,
    text,
)

from src.database import Base
from src.domain.reflection.entities.book_reflection import ReflectionQuestion

_ANSWERS_ONLY = text("question IS NOT NULL")

# The primary key gives each note one role in a reflection; ``question`` names the
# question a note answers, and is NULL for a linked term/concept note.
book_reflection_notes = Table(
    "book_reflection_notes",
    Base.metadata,
    Column(
        "book_reflection_id",
        Integer,
        ForeignKey("book_reflections.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "note_id",
        Integer,
        ForeignKey("notes.id", ondelete="CASCADE"),
        primary_key=True,
        index=True,
    ),
    Column("question", String(20), nullable=True),
    Column(
        "created_at",
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    ),
    CheckConstraint(
        "question IN ({})".format(", ".join(f"'{question}'" for question in ReflectionQuestion)),
        name="ck_book_reflection_notes_question",
    ),
    Index(
        "uq_book_reflection_notes_question",
        "book_reflection_id",
        "question",
        unique=True,
        postgresql_where=_ANSWERS_ONLY,
        sqlite_where=_ANSWERS_ONLY,
    ),
)
