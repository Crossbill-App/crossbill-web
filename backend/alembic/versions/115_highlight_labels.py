"""Highlight styles become per-colour labels

A label now names a colour, in one book or globally, and lives in highlight_labels.
The highlight_styles table, with its ui_color, and highlights.highlight_style_id go.

What becomes of each highlight_styles row:

- With a label and one of KOReader's nine colours, whether or not it names a drawing
  style: the label of its scope (the book, or global) and colour. Of several rows
  landing on the same scope and colour, the colour-only one wins; with none, the one
  with the most live highlights, the oldest among equals.
- With a label and a drawing style but no colour: dropped, and counted in the log.
  A label on a row with neither, or on a colour outside the nine, is dropped and
  counted the same way.
- Without a label: dropped.

Highlights are left as they are: each has carried its own colour and drawing style
since migration 114.

Downgrade restores the dropped table and column empty; the labels do not go back.

Revision ID: 115
Revises: 114
"""

import logging
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "115"
down_revision: str | Sequence[str] | None = "114"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

logger = logging.getLogger("alembic.runtime.migration")

IN_A_BOOK = sa.text("book_id IS NOT NULL")
GLOBAL = sa.text("book_id IS NULL")

LABELABLE_COLORS = frozenset(
    {"yellow", "orange", "red", "purple", "blue", "cyan", "green", "olive", "gray"}
)

styles = sa.table(
    "highlight_styles",
    sa.column("id"),
    sa.column("user_id"),
    sa.column("book_id"),
    sa.column("device_color"),
    sa.column("device_style"),
    sa.column("label"),
)
highlights = sa.table(
    "highlights",
    sa.column("highlight_style_id"),
    sa.column("deleted_at"),
)


def upgrade() -> None:
    """Create highlight_labels, move the labels into it, then drop what held them."""
    labels = op.create_table(
        "highlight_labels",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "book_id", sa.Integer(), sa.ForeignKey("books.id", ondelete="CASCADE"), nullable=True
        ),
        sa.Column("color", sa.String(50), nullable=False),
        sa.Column("label", sa.String(255), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_highlight_labels_book_id", "highlight_labels", ["book_id"])
    op.create_index(
        "uq_highlight_labels_book",
        "highlight_labels",
        ["user_id", "book_id", "color"],
        unique=True,
        postgresql_where=IN_A_BOOK,
        sqlite_where=IN_A_BOOK,
    )
    op.create_index(
        "uq_highlight_labels_global",
        "highlight_labels",
        ["user_id", "color"],
        unique=True,
        postgresql_where=GLOBAL,
        sqlite_where=GLOBAL,
    )

    _move_labels(op.get_bind(), labels)

    op.drop_column("highlights", "highlight_style_id")
    op.drop_table("highlight_styles")


def downgrade() -> None:
    """Restore highlight_styles and highlights.highlight_style_id, both empty."""
    op.create_table(
        "highlight_styles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "book_id",
            sa.Integer(),
            sa.ForeignKey("books.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        ),
        sa.Column("device_color", sa.String(50), nullable=True),
        sa.Column("device_style", sa.String(50), nullable=True),
        sa.Column("label", sa.String(255), nullable=True),
        sa.Column("ui_color", sa.String(20), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    for name, book, color, style in (
        ("uq_hs_all", True, True, True),
        ("uq_hs_book_color", True, True, False),
        ("uq_hs_book_style", True, False, True),
        ("uq_hs_book_none", True, False, False),
        ("uq_hs_global_combo", False, True, True),
        ("uq_hs_global_color", False, True, False),
        ("uq_hs_global_style", False, False, True),
    ):
        levels = {"book_id": book, "device_color": color, "device_style": style}
        where = sa.text(
            " AND ".join(f"{column} IS {'NOT ' if on else ''}NULL" for column, on in levels.items())
        )
        op.create_index(
            name,
            "highlight_styles",
            ["user_id", *(column for column, on in levels.items() if on)],
            unique=True,
            postgresql_where=where,
            sqlite_where=where,
        )
    op.add_column(
        "highlights",
        sa.Column(
            "highlight_style_id",
            sa.Integer(),
            sa.ForeignKey("highlight_styles.id", ondelete="SET NULL"),
            nullable=True,
            index=True,
        ),
    )
    op.drop_table("highlight_labels")


def _move_labels(connection: sa.Connection, labels: sa.Table) -> None:
    live_highlights = (
        sa.select(sa.func.count())
        .where(
            highlights.c.highlight_style_id == styles.c.id,
            highlights.c.deleted_at.is_(None),
        )
        .scalar_subquery()
    )
    labelled = connection.execute(
        sa.select(
            styles.c.id,
            styles.c.user_id,
            styles.c.book_id,
            sa.func.nullif(styles.c.device_color, "").label("color"),
            sa.func.nullif(styles.c.device_style, "").label("drawing_style"),
            styles.c.label,
            live_highlights.label("live_highlights"),
        )
    ).all()
    labelled = [row for row in labelled if row.label and row.label.strip()]

    drawing_style_only = sum(
        row.color is None and row.drawing_style is not None for row in labelled
    )
    colourless = sum(row.color is None and row.drawing_style is None for row in labelled)
    unlabelable = sum(
        row.color is not None and row.color not in LABELABLE_COLORS for row in labelled
    )

    # Worst candidate first, so the last one written for a scope and colour wins:
    # the colour-only row, else the one with the most live highlights, else the oldest.
    by_preference = sorted(
        (row for row in labelled if row.color in LABELABLE_COLORS),
        key=lambda row: (row.drawing_style is None, row.live_highlights, -row.id),
    )
    winners = {(row.user_id, row.book_id, row.color): row.label.strip() for row in by_preference}
    if winners:
        connection.execute(
            labels.insert(),
            [
                {"user_id": user_id, "book_id": book_id, "color": color, "label": label}
                for (user_id, book_id, color), label in winners.items()
            ],
        )

    logger.info(
        "highlight_labels: kept %d labels, dropped %d drawing-style-only labels, "
        "%d labels on styles with neither colour nor drawing style and "
        "%d labels on colours outside KOReader's nine",
        len(winners),
        drawing_style_only,
        colourless,
        unlabelable,
    )
