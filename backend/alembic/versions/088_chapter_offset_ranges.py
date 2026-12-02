"""Store where each chapter's own text ends, next to where it starts

A chapter's Character Offsets come in pairs, both set or both ``NULL``. The app
recomputes every book whose ``offsets_version`` is ``NULL`` in the background after
it starts, and that run writes both offsets of each chapter. So this revision clears
the starts it has no end for and marks their books for the run.

Revision ID: 088
Revises: 087
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "088"
down_revision: str | Sequence[str] | None = "087"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("chapters", sa.Column("end_offset", sa.Integer(), nullable=True))
    op.execute(
        "UPDATE books SET offsets_version = NULL"
        " WHERE id IN (SELECT book_id FROM chapters WHERE start_offset IS NOT NULL)"
    )
    op.execute("UPDATE chapters SET start_offset = NULL")
    op.create_check_constraint(
        "ck_chapters_offsets_paired", "chapters", "(start_offset IS NULL) = (end_offset IS NULL)"
    )
    op.create_check_constraint(
        "ck_chapters_offsets_ordered", "chapters", "start_offset <= end_offset"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("ck_chapters_offsets_ordered", "chapters", type_="check")
    op.drop_constraint("ck_chapters_offsets_paired", "chapters", type_="check")
    op.drop_column("chapters", "end_offset")
