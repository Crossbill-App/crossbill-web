"""Drop highlights.locator and reading_sessions.end_locator

A Readium Locator is derived from the xpoints when the Web Reader reads it, so
none is stored.

Downgrade restores the columns empty and optional: the dropped Locators are lost.

Revision ID: 117
Revises: 116
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "117"
down_revision: str | Sequence[str] | None = "116"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_LOCATOR_JSON = sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")

DROPPED = (("highlights", "locator"), ("reading_sessions", "end_locator"))


def upgrade() -> None:
    """Upgrade schema."""
    for table, column in DROPPED:
        op.drop_column(table, column)


def downgrade() -> None:
    """Downgrade schema."""
    for table, column in DROPPED:
        op.add_column(table, sa.Column(column, _LOCATOR_JSON, nullable=True))
