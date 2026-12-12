"""Rename highlights.removed_from_devices_at to withheld_at

The column holds when the reader deleted the highlight on an e-reader, which
the glossary calls Withheld.

Revision ID: 119
Revises: 118
"""

from collections.abc import Sequence

from alembic import op

revision: str = "119"
down_revision: str | Sequence[str] | None = "118"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("highlights", "removed_from_devices_at", new_column_name="withheld_at")
    op.execute(
        "ALTER INDEX ix_highlights_removed_from_devices_at RENAME TO ix_highlights_withheld_at"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "ALTER INDEX ix_highlights_withheld_at RENAME TO ix_highlights_removed_from_devices_at"
    )
    op.alter_column("highlights", "withheld_at", new_column_name="removed_from_devices_at")
