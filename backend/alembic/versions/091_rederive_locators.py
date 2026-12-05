"""Derive the Locators of every highlight and reading session again

Until #1088 a stored Locator was made by ``xpoint-cfi``. ``crossbill-location``
writes one differently: ``text.highlight`` is the rendered text, with whitespace
collapsed and a newline between blocks, and ``locations.progression`` counts
characters by the offset rule. New rows are written that way already; this
rewrites the older ones, so that how a highlight draws does not depend on when
its row was written. A Locator is derived from the stored xpointers and the EPUB
and is never the authority on a position, so nothing is lost.

It marks every book with an EPUB for the offsets recompute the worker runs after
the app starts, which derives the book's Locators again along with its offsets
(#1094). Until a book's turn comes, its rows keep their older Locators, which
still resolve. A Locator the Web Reader wrote is left as the browser sent it.

Until #1094 this revision ran the Readium backfill itself, so a database already
past it had its Locators rewritten then.

Revision ID: 091
Revises: 090
"""

from collections.abc import Sequence

from alembic import op

revision: str = "091"
down_revision: str | Sequence[str] | None = "090"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Mark every book with an EPUB for the recompute, which derives its Locators."""
    op.execute("UPDATE books SET offsets_version = NULL WHERE ebook_file IS NOT NULL")


def downgrade() -> None:
    """No-op: the older Locators cannot be made again, and the newer ones resolve."""
