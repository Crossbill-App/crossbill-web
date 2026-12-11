"""Drop web_reading_positions.reading_session_id

Which Reading Session a Page View joins is decided by the Page View's own time,
so the position no longer points at an open session.

Downgrade restores the column empty.

Revision ID: 116
Revises: 115
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "116"
down_revision: str | Sequence[str] | None = "115"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_column("web_reading_positions", "reading_session_id")


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column(
        "web_reading_positions",
        sa.Column(
            "reading_session_id",
            sa.Integer(),
            sa.ForeignKey("reading_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
