"""Rename reading_sessions.end_xpoint and end_offset to stop_xpoint and stop_offset

The columns hold a Reading Session's Stop: where the Page View shown last
starts, which can lie before where the session began.

Revision ID: 118
Revises: 117
"""

from collections.abc import Sequence

from alembic import op

revision: str = "118"
down_revision: str | Sequence[str] | None = "117"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

RENAMED = (("end_xpoint", "stop_xpoint"), ("end_offset", "stop_offset"))


def upgrade() -> None:
    """Upgrade schema."""
    for old, new in RENAMED:
        op.alter_column("reading_sessions", old, new_column_name=new)


def downgrade() -> None:
    """Downgrade schema."""
    for old, new in RENAMED:
        op.alter_column("reading_sessions", new, new_column_name=old)
