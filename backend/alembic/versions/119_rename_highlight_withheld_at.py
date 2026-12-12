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


def _rename(old: str, new: str) -> None:
    op.alter_column("highlights", f"{old}_at", new_column_name=f"{new}_at")
    op.execute(f"ALTER INDEX ix_highlights_{old}_at RENAME TO ix_highlights_{new}_at")


def upgrade() -> None:
    """Upgrade schema."""
    _rename("removed_from_devices", "withheld")


def downgrade() -> None:
    """Downgrade schema."""
    _rename("withheld", "removed_from_devices")
