"""Require both xpoints on every highlight

A highlight's xpoints are its canonical place in the book: the e-reader draws it
from them and every derived position starts from them. Highlights uploaded before
the KOReader plugin sent xpoints have a page and nothing else, so nothing can be
derived for them and the e-reader pull skips them. They are deleted here, with
everything that hangs off them through ``ON DELETE CASCADE``: flashcards,
bookmarks, tag and note links, reading session links and embeddings. The
remaining columns then become NOT NULL and non-empty.

An empty string counts as missing: the mapper has always read one as no xpoint.

Downgrade relaxes the columns again; the deleted highlights are not restored.

Revision ID: 085
Revises: 084
"""

import logging
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "085"
down_revision: str | Sequence[str] | None = "084"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# alembic.ini puts the root logger at WARNING and the ``alembic`` one at INFO,
# so a child of it is what shows up in the deploy log.
logger = logging.getLogger("alembic.highlight_xpoints")

CHECK_NAME = "ck_highlights_xpoints_present"


def upgrade() -> None:
    """Delete highlights without both xpoints, then require them."""
    deleted = op.get_bind().execute(
        sa.text(
            "DELETE FROM highlights "
            "WHERE start_xpoint IS NULL OR end_xpoint IS NULL "
            "OR start_xpoint = '' OR end_xpoint = ''"
        )
    )
    logger.info("Deleted %s highlights without xpoints", deleted.rowcount)

    op.alter_column("highlights", "start_xpoint", existing_type=sa.Text(), nullable=False)
    op.alter_column("highlights", "end_xpoint", existing_type=sa.Text(), nullable=False)
    op.create_check_constraint(CHECK_NAME, "highlights", "start_xpoint <> '' AND end_xpoint <> ''")


def downgrade() -> None:
    """Make the xpoints optional again; the deleted highlights stay deleted."""
    op.drop_constraint(CHECK_NAME, "highlights", type_="check")
    op.alter_column("highlights", "end_xpoint", existing_type=sa.Text(), nullable=True)
    op.alter_column("highlights", "start_xpoint", existing_type=sa.Text(), nullable=True)
