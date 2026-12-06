"""Identify a chapter by its number in the book, not by its name under its parent

A table of contents may repeat a name under one parent, so the unique name per parent
goes. The chapter number, the chapter's position in the table of contents, becomes
required, at least 1 and unique within its book. Every stored chapter has a number
from 1 upwards, unique in its book, so no row changes.

Downgrade makes the number optional again and restores the unique name per parent,
which fails while a book holds two chapters of one name under one parent.

Revision ID: 101
Revises: 100
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "101"
down_revision: str | Sequence[str] | None = "100"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME_PER_PARENT = "uq_chapter_per_book"
NUMBER_PER_BOOK = "uq_chapters_book_number"
NUMBER_POSITIVE = "ck_chapters_number_positive"


def upgrade() -> None:
    """Drop the unique name per parent and require a positive number unique per book."""
    op.drop_constraint(NAME_PER_PARENT, "chapters", type_="unique")
    op.alter_column("chapters", "chapter_number", existing_type=sa.Integer(), nullable=False)
    op.create_check_constraint(NUMBER_POSITIVE, "chapters", "chapter_number >= 1")
    op.create_unique_constraint(NUMBER_PER_BOOK, "chapters", ["book_id", "chapter_number"])


def downgrade() -> None:
    """Make the number optional again and restore the unique name per parent."""
    op.drop_constraint(NUMBER_PER_BOOK, "chapters", type_="unique")
    op.drop_constraint(NUMBER_POSITIVE, "chapters", type_="check")
    op.alter_column("chapters", "chapter_number", existing_type=sa.Integer(), nullable=True)
    op.create_unique_constraint(NAME_PER_PARENT, "chapters", ["book_id", "parent_id", "name"])
