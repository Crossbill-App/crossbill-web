"""Drop the page number a highlight was made on

The e-reader's page number of a reflowed EPUB depends on the device's screen and
font. Character Offsets carry a highlight's place in the book.

Downgrade restores the column as nullable and empty, with its index.

Revision ID: 104
Revises: 103
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "104"
down_revision: str | Sequence[str] | None = "103"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


PAGE_INDEX = "ix_highlights_user_book_page"


def upgrade() -> None:
    """Drop highlights.page and its index."""
    op.drop_index(PAGE_INDEX, table_name="highlights")
    op.drop_column("highlights", "page")


def downgrade() -> None:
    """Restore highlights.page as a nullable integer, with its index."""
    op.add_column("highlights", sa.Column("page", sa.Integer(), nullable=True))
    op.create_index(PAGE_INDEX, "highlights", ["user_id", "book_id", "page"])
