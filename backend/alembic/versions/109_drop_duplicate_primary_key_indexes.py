"""Drop the indexes that only repeat a primary key

16 tables were created with index=True on their id column, which built a plain
ix_<table>_id index next to the unique index the primary key already has. Six
association tables index the leading column of their two-column primary key, and
the primary key's own index serves every lookup on that column. Each of these
indexes cost a write on every insert and served no query. The index on the second
column of an association table stays.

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

REDUNDANT_INDEXES = {
    **dict.fromkeys(TABLES, "id"),
    **{table: key[0] for table, key in ASSOCIATION_KEYS.items()},
}


def upgrade() -> None:
    for table, column in REDUNDANT_INDEXES.items():
        op.drop_index(f"ix_{table}_{column}", table_name=table)


def downgrade() -> None:
    for table, column in REDUNDANT_INDEXES.items():
        op.create_index(f"ix_{table}_{column}", table, [column], unique=False)
