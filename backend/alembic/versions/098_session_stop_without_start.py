"""Let a reading session store where it stopped without where it began

A KOReader session is stored as its Page Views and where the reader stopped, so
its start offset is NULL beside a set end offset.

Revision ID: 098
Revises: 097
"""

from collections.abc import Sequence

from alembic import op

revision: str = "098"
down_revision: str | Sequence[str] | None = "097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAIRED_CHECK = "ck_reading_sessions_offsets_paired"


def upgrade() -> None:
    op.drop_constraint(PAIRED_CHECK, "reading_sessions", type_="check")


def downgrade() -> None:
    op.execute(
        "UPDATE reading_sessions SET end_offset = NULL"
        " WHERE start_offset IS NULL AND end_offset IS NOT NULL"
    )
    op.create_check_constraint(
        PAIRED_CHECK, "reading_sessions", "(start_offset IS NULL) = (end_offset IS NULL)"
    )
