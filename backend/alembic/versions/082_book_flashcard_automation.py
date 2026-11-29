"""Give books two switches for flashcard automation

Both are off for every existing book: review automation is opt-in per book.

Revision ID: 082
Revises: 081
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "082"
down_revision: str | Sequence[str] | None = "081"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

COLUMNS = ("auto_generate_flashcards", "review_at_session_start")


def upgrade() -> None:
    """Upgrade schema."""
    for column in COLUMNS:
        op.add_column(
            "books",
            sa.Column(column, sa.Boolean(), nullable=False, server_default=sa.false()),
        )


def downgrade() -> None:
    """Downgrade schema."""
    for column in COLUMNS:
        op.drop_column("books", column)
