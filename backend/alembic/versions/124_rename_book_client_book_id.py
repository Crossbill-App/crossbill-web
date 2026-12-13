"""Rename books.client_book_id to ereader_book_id

The column holds the id the e-reader names the book by, which the glossary
calls the E-reader Book ID.

Revision ID: 124
Revises: 123
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "124"
down_revision: str | Sequence[str] | None = "123"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _rename(old: str, new: str) -> None:
    op.drop_index(f"uq_book_{old}", table_name="books")
    op.alter_column("books", old, new_column_name=new)
    op.create_index(
        f"uq_book_{new}",
        "books",
        ["user_id", new],
        unique=True,
        postgresql_where=sa.text(f"{new} IS NOT NULL"),
        sqlite_where=sa.text(f"{new} IS NOT NULL"),
    )


def upgrade() -> None:
    """Upgrade schema."""
    _rename("client_book_id", "ereader_book_id")


def downgrade() -> None:
    """Downgrade schema."""
    _rename("ereader_book_id", "client_book_id")
