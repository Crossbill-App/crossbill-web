"""Drop the user_id indexes on notes and flashcards

Each table has a wider plain index that leads with user_id:
ix_notes_user_id_created_at and ix_flashcards_user_id_status_due. PostgreSQL
serves every lookup on user_id alone from the wider index, so the
single-column index costs a write on every insert and serves no query.

Downgrade creates the indexes again.

Revision ID: 111
Revises: 110
"""

from collections.abc import Sequence

from alembic import op

revision: str = "111"
down_revision: str | Sequence[str] | None = "110"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Index name to its table and columns.
REDUNDANT_INDEXES: dict[str, tuple[str, tuple[str, ...]]] = {
    "ix_notes_user_id": ("notes", ("user_id",)),
    "ix_flashcards_user_id": ("flashcards", ("user_id",)),
}


def upgrade() -> None:
    for name, (table, _) in REDUNDANT_INDEXES.items():
        op.drop_index(name, table_name=table)


def downgrade() -> None:
    for name, (table, columns) in REDUNDANT_INDEXES.items():
        op.create_index(name, table, list(columns), unique=False)
