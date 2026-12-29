"""Store a book's rating

Downgrade drops the column, and every Book Rating with it.

Revision ID: 137
Revises: 136
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "137"
down_revision: str | Sequence[str] | None = "136"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RATING_CHECK = "ck_books_rating_half_steps"


def upgrade() -> None:
    op.add_column("books", sa.Column("rating", sa.Float(), nullable=True))
    op.create_check_constraint(
        RATING_CHECK, "books", "rating IN (0.5, 1, 1.5, 2, 2.5, 3, 3.5, 4, 4.5, 5)"
    )


def downgrade() -> None:
    op.drop_constraint(RATING_CHECK, "books", type_="check")
    op.drop_column("books", "rating")
