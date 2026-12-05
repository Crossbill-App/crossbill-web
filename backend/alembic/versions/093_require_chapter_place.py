"""Require a place in the text on every chapter

Deletes each chapter without a place: one with no start xpoint, which only an
application version from before chapters were read from the EPUB could store, or one
whose xpoint the offsets recompute could not place. What hangs off a deleted chapter
goes with it, except the chapters under it, which move to the chapter above, and its
highlights, which stay in the book.

Rewrites every ``end_xpoint`` to name the place of ``end_offset``: the start xpoint of
the first chapter in reading order that starts there, ``NULL`` for a chapter whose
text runs to the end of the book.

Downgrade makes the columns optional again; the deleted chapters and the old end
xpoints cannot be recovered.

Revision ID: 093
Revises: 092
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "093"
down_revision: str | Sequence[str] | None = "092"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

PAIRED_CHECK = "ck_chapters_offsets_paired"

REQUIRED_COLUMNS = (
    ("start_xpoint", sa.Text()),
    ("start_offset", sa.Integer()),
    ("end_offset", sa.Integer()),
)

MOVE_UP_ONE_LEVEL = sa.text(
    "UPDATE chapters SET parent_id ="
    " (SELECT above.parent_id FROM chapters AS above WHERE above.id = chapters.parent_id)"
    " WHERE parent_id IN"
    " (SELECT id FROM chapters WHERE start_xpoint IS NULL OR start_offset IS NULL)"
)

DELETE_WITHOUT_A_PLACE = sa.text(
    "DELETE FROM chapters WHERE start_xpoint IS NULL OR start_offset IS NULL"
)

END_WHERE_THE_TEXT_ENDS = sa.text(
    "UPDATE chapters SET end_xpoint ="
    " (SELECT starting.start_xpoint FROM chapters AS starting"
    " WHERE starting.book_id = chapters.book_id"
    " AND starting.start_offset = chapters.end_offset"
    " ORDER BY starting.chapter_number, starting.id LIMIT 1)"
)


def upgrade() -> None:
    """Delete the chapters without a place, rewrite the end xpoints, require the place."""
    connection = op.get_bind()
    _delete_chapters_without_a_place(connection)
    connection.execute(END_WHERE_THE_TEXT_ENDS)
    op.drop_constraint(PAIRED_CHECK, "chapters", type_="check")
    for column, column_type in REQUIRED_COLUMNS:
        op.alter_column("chapters", column, existing_type=column_type, nullable=False)


def downgrade() -> None:
    """Make a chapter's place optional again."""
    for column, column_type in REQUIRED_COLUMNS:
        op.alter_column("chapters", column, existing_type=column_type, nullable=True)
    op.create_check_constraint(
        PAIRED_CHECK, "chapters", "(start_offset IS NULL) = (end_offset IS NULL)"
    )


def _delete_chapters_without_a_place(connection: sa.Connection) -> None:
    # Each pass lifts the chapters under a doomed chapter one level, so a chain of
    # doomed chapters takes one pass per link.
    while connection.execute(MOVE_UP_ONE_LEVEL).rowcount:
        pass
    connection.execute(DELETE_WITHOUT_A_PLACE)
