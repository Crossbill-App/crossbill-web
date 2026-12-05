"""Mark every book with an EPUB for the offsets recompute, to derive its Locators

The worker's offsets recompute derives a book's Locators again along with its
offsets (#1094), so this takes over from revisions 076 and 091, which ran the
Readium backfill: a database that did not run them gets its Locators derived by
``crossbill-location``, the way new rows are written. A row keeps the Locator it
has until its book's turn comes, and a Locator the Web Reader wrote is left as
the browser sent it.

On a database that did run them, the recompute writes the same offsets and
Locators again, once, in the background.

Revision ID: 094
Revises: 093
"""

from collections.abc import Sequence

from alembic import op

revision: str = "094"
down_revision: str | Sequence[str] | None = "093"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Mark every book with an EPUB for the recompute, which derives its Locators."""
    op.execute("UPDATE books SET offsets_version = NULL WHERE ebook_file IS NOT NULL")


def downgrade() -> None:
    """No-op: the recompute has nothing to undo."""
