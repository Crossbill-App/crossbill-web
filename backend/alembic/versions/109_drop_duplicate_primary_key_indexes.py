"""Drop the indexes that only repeat the leading columns of a unique index

16 tables were created with index=True on their id column, which built a plain
ix_<table>_id index next to the unique index the primary key already has. Six
association tables index the leading column of their two-column primary key, and
seven more indexes sit on the leading columns of a unique constraint. The index
behind the key or constraint serves every lookup on its leading columns, so each
of these indexes cost a write on every insert and served no query the other could
not. The index on the second column of an association table stays.

Downgrade creates the indexes again.

Revision ID: 109
Revises: 108
"""

from collections.abc import Sequence

from alembic import op

revision: str = "109"
down_revision: str | Sequence[str] | None = "108"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = (
    "ai_chat_sessions",
    "book_reflections",
    "bookmarks",
    "books",
    "chapters",
    "embeddings",
    "flashcards",
    "highlights",
    "job_batches",
    "notes",
    "reading_sessions",
    "refresh_tokens",
    "tag_groups",
    "tags",
    "users",
    "web_reading_positions",
)

# Association tables, each with its two primary key columns in key order.
ASSOCIATION_KEYS = {
    "book_reflection_notes": ("book_reflection_id", "note_id"),
    "highlight_tags": ("highlight_id", "tag_id"),
    "note_books": ("note_id", "book_id"),
    "note_chapters": ("note_id", "chapter_id"),
    "note_highlights": ("note_id", "highlight_id"),
    "note_tags": ("note_id", "tag_id"),
}

# Plain indexes on the leading columns of a unique constraint of the same table:
# the index, its table and columns, then the columns of the constraint.
UNIQUE_PREFIX_INDEXES = {
    "ix_book_reflections_book_id": ("book_reflections", ("book_id",), ("book_id",)),
    "ix_highlights_user_book": (
        "highlights",
        ("user_id", "book_id"),
        ("user_id", "book_id", "content_hash"),
    ),
    "ix_highlights_user_id": ("highlights", ("user_id",), ("user_id", "book_id", "content_hash")),
    "ix_reading_sessions_user_id": ("reading_sessions", ("user_id",), ("user_id", "content_hash")),
    "ix_tag_groups_book_id": ("tag_groups", ("book_id",), ("book_id", "name")),
    "ix_tags_user_id": ("tags", ("user_id",), ("user_id", "book_id", "name")),
    "ix_web_reading_positions_user_id": (
        "web_reading_positions",
        ("user_id",),
        ("user_id", "book_id"),
    ),
}

# Index name to its table and columns.
REDUNDANT_INDEXES: dict[str, tuple[str, tuple[str, ...]]] = {
    **{f"ix_{table}_id": (table, ("id",)) for table in TABLES},
    **{f"ix_{table}_{key[0]}": (table, key[:1]) for table, key in ASSOCIATION_KEYS.items()},
    **{name: (table, columns) for name, (table, columns, _) in UNIQUE_PREFIX_INDEXES.items()},
}


def upgrade() -> None:
    for name, (table, _) in REDUNDANT_INDEXES.items():
        op.drop_index(name, table_name=table)


def downgrade() -> None:
    for name, (table, columns) in REDUNDANT_INDEXES.items():
        op.create_index(name, table, list(columns), unique=False)
