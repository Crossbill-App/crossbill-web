"""Require Character Offsets on every highlight and drop the Position columns

The offsets were counted by the ``recompute_book_offsets`` worker job, not by a
migration, so this revision refuses to run, changing nothing, until that job has
counted every highlight and every book with an EPUB by the current rule.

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

# The counting rule's version when this revision was written; a later rule must not
# change what this revision checks.
OFFSETS_RULE_VERSION = 1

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


def upgrade() -> None:
    """Check every offset is counted, require the highlights', drop the Position columns."""
    _require_counted_offsets(op.get_bind())
    op.drop_constraint(PAIRED_CHECK, "highlights", type_="check")
    for column in ("start_offset", "end_offset"):
        op.alter_column("highlights", column, existing_type=sa.Integer(), nullable=False)
    for table, column in POSITION_COLUMNS:
        op.drop_column(table, column)


def downgrade() -> None:
    """Make the highlights' offsets optional again and restore the Position columns empty."""
    for table, column in reversed(POSITION_COLUMNS):
        op.add_column(table, sa.Column(column, sa.JSON(), nullable=True))
    for column in ("end_offset", "start_offset"):
        op.alter_column("highlights", column, existing_type=sa.Integer(), nullable=True)
    op.create_check_constraint(
        PAIRED_CHECK, "highlights", "(start_offset IS NULL) = (end_offset IS NULL)"
    )


def _require_counted_offsets(connection: sa.Connection) -> None:
    uncounted_highlights = connection.execute(
        sa.text("SELECT count(*) FROM highlights WHERE start_offset IS NULL OR end_offset IS NULL")
    ).scalar_one()
    uncounted_books = connection.execute(
        sa.text(
            "SELECT count(*) FROM books WHERE ebook_file IS NOT NULL"
            " AND offsets_version IS DISTINCT FROM :rule_version"
        ),
        {"rule_version": OFFSETS_RULE_VERSION},
    ).scalar_one()
    problems = []
    if uncounted_highlights:
        problems.append(f"{uncounted_highlights} highlight(s) have no Character Offsets")
    if uncounted_books:
        problems.append(
            f"{uncounted_books} book(s) with an EPUB have offsets_version other than"
            f" {OFFSETS_RULE_VERSION}"
        )
    if problems:
        raise RuntimeError(
            "Cannot drop the Position columns: "
            + "; ".join(problems)
            + ". Let the recompute_book_offsets worker job finish, or delete the books"
            " it cannot count, then run this migration again."
        )
