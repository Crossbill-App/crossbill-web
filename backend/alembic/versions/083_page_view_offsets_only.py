"""Place Page Views by character offsets alone

Drops start_position, end_position and position_source_hash: the offsets
already order Page Views through the whole book, and nothing reads the rest.
Downgrade restores the columns nullable, since the values cannot be recovered.

Revision ID: 083
Revises: 082
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "083"
down_revision: str | Sequence[str] | None = "082"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    for column in ("start_position", "end_position", "position_source_hash"):
        op.drop_column("page_views", column)


def downgrade() -> None:
    """Downgrade schema."""
    op.add_column("page_views", sa.Column("start_position", sa.JSON(), nullable=True))
    op.add_column("page_views", sa.Column("end_position", sa.JSON(), nullable=True))
    op.add_column("page_views", sa.Column("position_source_hash", sa.String(64), nullable=True))
