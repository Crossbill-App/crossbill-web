"""Store when a book was last active, and index it for the recent books

The landing page lists a user's books by the later of last_viewed and
last_synced. Neither stamp's index serves an order computed from both, so every
load read and sorted the user's whole library. last_active stores that later stamp,
and the index with user_id lets the list stop after the books it shows. That
index also serves every lookup on user_id alone, so ix_books_user_id goes.

Downgrade drops the column, whose two stamps are still there, and restores
ix_books_user_id.

Revision ID: 134
Revises: 133
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "134"
down_revision: str | Sequence[str] | None = "133"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "ix_books_user_id_last_active"

BACKFILL = """
UPDATE books
SET last_active = GREATEST(last_viewed, last_synced)
WHERE last_viewed IS NOT NULL OR last_synced IS NOT NULL
"""


def upgrade() -> None:
    op.add_column("books", sa.Column("last_active", sa.DateTime(timezone=True), nullable=True))
    op.execute(BACKFILL)
    op.create_index(INDEX, "books", ["user_id", "last_active"])
    op.drop_index("ix_books_user_id", table_name="books")


def downgrade() -> None:
    op.create_index("ix_books_user_id", "books", ["user_id"])
    op.drop_index(INDEX, table_name="books")
    op.drop_column("books", "last_active")
