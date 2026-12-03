"""Store every highlight under the chapter its start offset falls in

A highlight synced from an e-reader used to be stored under the chapter whose
number the device sent, which named the wrong chapter, or none, whenever the
device and the server numbered the table of contents differently. Highlights are
now attributed by Character Offset when they are stored, and this moves the
older rows to the same rule: the chapter of the same book whose
``[start_offset, end_offset)`` holds the highlight's ``start_offset``, and no
chapter when none does. Soft-deleted highlights are included, so one that is
later restored comes back under the right chapter.

A book whose offsets no rule has counted yet is left alone: its chapters have
no ranges to go by, and the recompute attributes its highlights when it counts
them.

Revision ID: 092
Revises: 091
"""

from collections.abc import Sequence

from sqlalchemy import Connection, text

from alembic import op

revision: str = "092"
down_revision: str | Sequence[str] | None = "091"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _attribute_by_offset(op.get_bind())


def downgrade() -> None:
    """No-op: the chapter numbers the devices sent were never stored."""


def _attribute_by_offset(connection: Connection) -> None:
    connection.execute(
        text(
            """
            UPDATE highlights
            SET chapter_id = (
                SELECT chapters.id
                FROM chapters
                WHERE chapters.book_id = highlights.book_id
                  AND chapters.start_offset <= highlights.start_offset
                  AND highlights.start_offset < chapters.end_offset
                ORDER BY chapters.id
                LIMIT 1
            )
            WHERE EXISTS (
                SELECT 1
                FROM books
                WHERE books.id = highlights.book_id
                  AND books.offsets_version IS NOT NULL
            )
            """
        )
    )
