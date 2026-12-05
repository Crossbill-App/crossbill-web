"""Require the Character Offset on every web reading position

Refuses to run, changing nothing, while a position lacks it: it repairs no row.

Downgrade makes the offset optional again.

Revision ID: 096
Revises: 095
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "096"
down_revision: str | Sequence[str] | None = "095"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

POSITIONS_WITHOUT_AN_OFFSET = sa.text(
    'SELECT id FROM web_reading_positions WHERE "offset" IS NULL ORDER BY id'
)

DELETE_POSITIONS_WITHOUT_AN_OFFSET = 'DELETE FROM web_reading_positions WHERE "offset" IS NULL'


def upgrade() -> None:
    """Refuse unless every web reading position has its offset, then require it."""
    _require_offsets(op.get_bind())
    op.alter_column("web_reading_positions", "offset", existing_type=sa.Integer(), nullable=False)


def downgrade() -> None:
    """Make the offset of a web reading position optional again."""
    op.alter_column("web_reading_positions", "offset", existing_type=sa.Integer(), nullable=True)


def _require_offsets(connection: sa.Connection) -> None:
    without_offset = connection.execute(POSITIONS_WITHOUT_AN_OFFSET).scalars().all()
    if without_offset:
        raise RuntimeError(
            "Cannot require the offset on every web reading position:"
            f" {len(without_offset)} position(s) have no offset:"
            f" ids {', '.join(map(str, without_offset))}. Delete those rows:"
            f" {DELETE_POSITIONS_WITHOUT_AN_OFFSET}. The reader's next page turn in the"
            " web reader records the position again."
            " Then deploy this release again."
        )
