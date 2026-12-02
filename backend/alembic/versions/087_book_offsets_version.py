"""Record which counting rule a book's Character Offsets were computed by

Offsets counted by different rules share the same columns, so a book records the
version of the rule that last recomputed all of its rows. ``NULL`` means no rule
has: every book stored before this revision, whose offsets were counted by the
rule the app used before crossbill-location. The app recomputes such books in the
background after it starts, so this revision only adds the column.

Revision ID: 087
Revises: 086
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "087"
down_revision: str | Sequence[str] | None = "086"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("books", sa.Column("offsets_version", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("books", "offsets_version")
