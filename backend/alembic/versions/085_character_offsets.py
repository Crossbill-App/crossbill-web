"""Add Character Offsets to highlights, reading sessions and web reading positions

A highlight's offsets bound its text, so they come in order. A reading session's
run from where it began to where the reader is now, which can lie before the
beginning. Every new column is nullable: rows stored before this revision have no
offsets.

Revision ID: 085
Revises: 084
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "085"
down_revision: str | Sequence[str] | None = "084"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    for table in ("highlights", "reading_sessions"):
        op.add_column(table, sa.Column("start_offset", sa.Integer(), nullable=True))
        op.add_column(table, sa.Column("end_offset", sa.Integer(), nullable=True))
        op.create_check_constraint(
            f"ck_{table}_offsets_paired",
            table,
            "(start_offset IS NULL) = (end_offset IS NULL)",
        )
    op.create_check_constraint(
        "ck_highlights_offsets_ordered", "highlights", "start_offset <= end_offset"
    )
    op.add_column("web_reading_positions", sa.Column("offset", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("web_reading_positions", "offset")
    op.drop_constraint("ck_highlights_offsets_ordered", "highlights", type_="check")
    for table in ("highlights", "reading_sessions"):
        op.drop_constraint(f"ck_{table}_offsets_paired", table, type_="check")
        op.drop_column(table, "end_offset")
        op.drop_column(table, "start_offset")
