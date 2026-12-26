"""A highlight's Star replaces its bookmark

Every bookmarked highlight becomes starred, at the time it was bookmarked, and the
bookmarks table goes.

Downgrade restores the table with a bookmark for every starred highlight.

Revision ID: 135
Revises: 134
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "135"
down_revision: str | Sequence[str] | None = "134"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

highlights = sa.table(
    "highlights",
    sa.column("id", sa.Integer),
    sa.column("starred_at", sa.DateTime(timezone=True)),
)
bookmarks = sa.table(
    "bookmarks",
    sa.column("highlight_id", sa.Integer),
    sa.column("created_at", sa.DateTime(timezone=True)),
)


def upgrade() -> None:
    op.add_column("highlights", sa.Column("starred_at", sa.DateTime(timezone=True), nullable=True))
    _star_bookmarked_highlights(op.get_bind())
    op.drop_table("bookmarks")


def downgrade() -> None:
    op.create_table(
        "bookmarks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "highlight_id",
            sa.Integer(),
            sa.ForeignKey("highlights.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_bookmarks_highlight_id", "bookmarks", ["highlight_id"], unique=True)
    _bookmark_starred_highlights(op.get_bind())
    op.drop_column("highlights", "starred_at")


def _star_bookmarked_highlights(connection: sa.Connection) -> None:
    bookmarked_at = (
        sa.select(bookmarks.c.created_at)
        .where(bookmarks.c.highlight_id == highlights.c.id)
        .scalar_subquery()
    )
    connection.execute(
        highlights.update()
        .where(highlights.c.id.in_(sa.select(bookmarks.c.highlight_id)))
        .values(starred_at=bookmarked_at)
    )


def _bookmark_starred_highlights(connection: sa.Connection) -> None:
    starred = sa.select(highlights.c.id, highlights.c.starred_at).where(
        highlights.c.starred_at.is_not(None)
    )
    connection.execute(bookmarks.insert().from_select(["highlight_id", "created_at"], starred))
