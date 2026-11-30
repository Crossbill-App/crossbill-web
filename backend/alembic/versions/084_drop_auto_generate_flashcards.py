"""Drop the books switch for automatic flashcard generation

Nothing generates flashcards when a chapter is read, so the switch had nothing
to switch. Downgrade restores it off for every book.

Revision ID: 084
Revises: 083
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "084"
down_revision: str | Sequence[str] | None = "083"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column("books", "auto_generate_flashcards")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "books",
        sa.Column(
            "auto_generate_flashcards", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
