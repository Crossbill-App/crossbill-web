"""Rename highlights.koreader_updated_at to ereader_updated_at

The column holds the time of the highlight's last edit on an e-reader, whichever
e-reader software recorded it.

Revision ID: 127
Revises: 126
"""

from collections.abc import Sequence

from alembic import op

revision: str = "127"
down_revision: str | Sequence[str] | None = "126"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("highlights", "koreader_updated_at", new_column_name="ereader_updated_at")


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("highlights", "ereader_updated_at", new_column_name="koreader_updated_at")
