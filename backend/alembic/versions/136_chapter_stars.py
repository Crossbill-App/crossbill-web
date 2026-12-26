"""Store when a chapter was starred

Downgrade drops the column, and every chapter's Star with it.

Revision ID: 136
Revises: 135
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "136"
down_revision: str | Sequence[str] | None = "135"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("chapters", sa.Column("starred_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("chapters", "starred_at")
