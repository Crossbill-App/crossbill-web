"""Rename books.author to authors

The column holds every author of the book, one per line.

Revision ID: 129
Revises: 128
"""

from collections.abc import Sequence

from alembic import op

revision: str = "129"
down_revision: str | Sequence[str] | None = "128"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("books", "author", new_column_name="authors")


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("books", "authors", new_column_name="author")
