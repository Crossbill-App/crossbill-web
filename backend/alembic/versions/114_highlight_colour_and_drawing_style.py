"""A highlight carries its own colour and drawing style

Both were known only through the highlight's highlight_styles row. They become
columns of highlights, copied from that row. A highlight with no style row, or
one whose row leaves the colour or the drawing style unset, takes the default.

The defaults are the Highlight entity's own, so the backfill and every highlight
made afterwards agree on them.

Revision ID: 114
Revises: 113
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op
from src.domain.reading.entities.highlight import DEFAULT_COLOR, DEFAULT_DRAWING_STYLE

revision: str = "114"
down_revision: str | Sequence[str] | None = "113"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# highlights column -> (the highlight_styles column it is copied from, its default)
COLUMNS = {
    "color": ("device_color", DEFAULT_COLOR),
    "drawing_style": ("device_style", DEFAULT_DRAWING_STYLE),
}


def upgrade() -> None:
    """Add both columns filled with the defaults, then copy what the style rows say."""
    for column, (_, default) in COLUMNS.items():
        op.add_column(
            "highlights",
            sa.Column(column, sa.String(50), nullable=False, server_default=default),
        )
    _copy_from_style_rows(op.get_bind())


def downgrade() -> None:
    """Drop both columns; the style rows still hold what they were copied from."""
    for column in COLUMNS:
        op.drop_column("highlights", column)


def _copy_from_style_rows(connection: sa.Connection) -> None:
    styles = sa.table(
        "highlight_styles", sa.column("id"), *(sa.column(c) for c, _ in COLUMNS.values())
    )
    highlights = sa.table(
        "highlights", sa.column("highlight_style_id"), *(sa.column(c) for c in COLUMNS)
    )
    connection.execute(
        sa.update(highlights)
        .where(highlights.c.highlight_style_id.is_not(None))
        .values(
            {
                column: sa.func.coalesce(
                    sa.select(sa.func.nullif(styles.c[source], ""))
                    .where(styles.c.id == highlights.c.highlight_style_id)
                    .scalar_subquery(),
                    highlights.c[column],
                )
                for column, (source, _) in COLUMNS.items()
            }
        )
    )
