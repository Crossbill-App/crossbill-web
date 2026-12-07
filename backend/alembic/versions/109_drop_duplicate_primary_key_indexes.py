"""Drop the index that doubles the primary key of 16 tables

Each of these tables was created with index=True on its id column, which built a
plain ix_<table>_id index next to the unique index the primary key already has.
The second index cost a write on every insert and served no query.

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


def upgrade() -> None:
    for table in TABLES:
        op.drop_index(f"ix_{table}_id", table_name=table)


def downgrade() -> None:
    for table in TABLES:
        op.create_index(f"ix_{table}_id", table, ["id"], unique=False)
