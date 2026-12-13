"""Rename highlights.koreader_note to highlight_note

The column holds the note the reader typed on the highlight, on an e-reader or
in the Web Reader, which the glossary calls a Highlight Note.

Revision ID: 123
Revises: 122
"""

from collections.abc import Sequence

from alembic import op

revision: str = "123"
down_revision: str | Sequence[str] | None = "122"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("highlights", "koreader_note", new_column_name="highlight_note")


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("highlights", "highlight_note", new_column_name="koreader_note")
