"""Rename books.ebook_file to epub_file

Every book's file is an EPUB.

Revision ID: 128
Revises: 127
"""

from collections.abc import Sequence

from alembic import op

revision: str = "128"
down_revision: str | Sequence[str] | None = "127"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("books", "ebook_file", new_column_name="epub_file")


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("books", "epub_file", new_column_name="ebook_file")
