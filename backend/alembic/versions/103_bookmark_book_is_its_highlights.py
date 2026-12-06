"""A bookmark's book is its highlight's book

The book stored next to the highlight goes, with its foreign key and index, so a
bookmark cannot name a book other than its highlight's.

Downgrade restores the column and fills it from each bookmark's highlight.

Revision ID: 103
Revises: 101
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "103"
down_revision: str | Sequence[str] | None = "101"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BOOK_FOREIGN_KEY = "bookmarks_book_id_fkey"
BOOK_INDEX = "ix_bookmarks_book_id"


def upgrade() -> None:
    """Drop the bookmark's own book."""
    op.drop_index(BOOK_INDEX, table_name="bookmarks")
    op.drop_constraint(BOOK_FOREIGN_KEY, "bookmarks", type_="foreignkey")
    op.drop_column("bookmarks", "book_id")


def downgrade() -> None:
    """Restore the bookmark's book from its highlight."""
    op.add_column("bookmarks", sa.Column("book_id", sa.Integer(), nullable=True))
    _fill_book_ids(op.get_bind())
    op.alter_column("bookmarks", "book_id", existing_type=sa.Integer(), nullable=False)
    op.create_foreign_key(
        BOOK_FOREIGN_KEY, "bookmarks", "books", ["book_id"], ["id"], ondelete="CASCADE"
    )
    op.create_index(BOOK_INDEX, "bookmarks", ["book_id"])


def _fill_book_ids(connection: sa.Connection) -> None:
    bookmarks = sa.table("bookmarks", sa.column("highlight_id"), sa.column("book_id"))
    highlights = sa.table("highlights", sa.column("id"), sa.column("book_id"))
    connection.execute(
        bookmarks.update().values(
            book_id=sa.select(highlights.c.book_id)
            .where(highlights.c.id == bookmarks.c.highlight_id)
            .scalar_subquery()
        )
    )
