"""A highlight takes one bookmark

The index on bookmarks.highlight_id becomes unique. Until now only a lookup before
the insert kept a highlight to one bookmark, so two creates at the same time could
both insert. Where that happened the oldest bookmark stays and the rest go.

Downgrade makes the index non-unique again. The deleted duplicates do not come back.

Revision ID: 105
Revises: 104
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "105"
down_revision: str | Sequence[str] | None = "104"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

HIGHLIGHT_INDEX = "ix_bookmarks_highlight_id"


def upgrade() -> None:
    """Keep the oldest bookmark of each highlight, then make the index unique."""
    _delete_duplicates(op.get_bind())
    op.drop_index(HIGHLIGHT_INDEX, table_name="bookmarks")
    op.create_index(HIGHLIGHT_INDEX, "bookmarks", ["highlight_id"], unique=True)


def downgrade() -> None:
    """Make the index non-unique again."""
    op.drop_index(HIGHLIGHT_INDEX, table_name="bookmarks")
    op.create_index(HIGHLIGHT_INDEX, "bookmarks", ["highlight_id"], unique=False)


def _delete_duplicates(connection: sa.Connection) -> None:
    bookmarks = sa.table("bookmarks", sa.column("id"), sa.column("highlight_id"))
    oldest = sa.select(sa.func.min(bookmarks.c.id)).group_by(bookmarks.c.highlight_id)
    connection.execute(bookmarks.delete().where(bookmarks.c.id.not_in(oldest)))
