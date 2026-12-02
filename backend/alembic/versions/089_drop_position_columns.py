"""Require Character Offsets on every highlight and drop the Position columns

The offsets were counted by the ``recompute_book_offsets`` worker job, not by a
migration, so this revision refuses to run, changing nothing, until that job has
counted every highlight and every book with an EPUB.

Downgrade restores the columns nullable; their values cannot be recovered.

Revision ID: 089
Revises: 088
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "089"
down_revision: str | Sequence[str] | None = "088"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# The first release whose worker runs ``recompute_book_offsets``.
COUNTING_RELEASE = "v0.36.0"

OFFSET_COLUMNS = ("start_offset", "end_offset")

POSITION_COLUMNS = (
    ("highlights", "position"),
    ("web_reading_positions", "position"),
    ("reading_sessions", "start_position"),
    ("reading_sessions", "end_position"),
    ("chapters", "start_position"),
    ("chapters", "end_position"),
    ("books", "end_position"),
)

PAIRED_CHECK = "ck_highlights_offsets_paired"

# ``ck_highlights_offsets_paired`` holds here, so a NULL start offset finds every
# highlight without offsets. Any counting rule's version proves a book was counted.
UNCOUNTED_BOOKS = sa.text(
    "SELECT id FROM books"
    " WHERE (ebook_file IS NOT NULL AND offsets_version IS NULL)"
    " OR id IN (SELECT book_id FROM highlights WHERE start_offset IS NULL)"
    " ORDER BY id"
)


def upgrade() -> None:
    """Refuse unless every offset is counted, then require highlight offsets and drop Position."""
    _require_counted_offsets(op.get_bind())
    op.drop_constraint(PAIRED_CHECK, "highlights", type_="check")
    for column in OFFSET_COLUMNS:
        op.alter_column("highlights", column, existing_type=sa.Integer(), nullable=False)
    for table, column in POSITION_COLUMNS:
        op.drop_column(table, column)


def downgrade() -> None:
    """Make the highlights' offsets optional again and restore the Position columns empty."""
    for table, column in POSITION_COLUMNS:
        op.add_column(table, sa.Column(column, sa.JSON(), nullable=True))
    for column in OFFSET_COLUMNS:
        op.alter_column("highlights", column, existing_type=sa.Integer(), nullable=True)
    op.create_check_constraint(
        PAIRED_CHECK, "highlights", "(start_offset IS NULL) = (end_offset IS NULL)"
    )


def _require_counted_offsets(connection: sa.Connection) -> None:
    uncounted = connection.execute(UNCOUNTED_BOOKS).scalars().all()
    if uncounted:
        raise RuntimeError(
            f"Cannot drop the Position columns: {len(uncounted)} book(s) have highlights"
            " without Character Offsets, or an EPUB whose offsets were never counted:"
            f" book ids {', '.join(map(str, uncounted))}."
            f" Deploy release {COUNTING_RELEASE} first and keep its app and worker running"
            " until the recompute_book_offsets job has counted them, or delete those"
            " books. Then deploy this release again."
        )
