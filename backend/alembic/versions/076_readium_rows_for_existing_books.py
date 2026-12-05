"""Derive the publication index and the locators of every book already holding an EPUB

The ingest paths #839 and #842 added only cover new writes: a book uploaded
before them had neither a stored publication index nor a Readium Locator on any
of its highlights or reading sessions. Until #1094 this revision filled that
backlog by running the Readium backfill, a use case of its own.

It now does nothing, and nothing is lost. A book with no publication index opens
in the web reader with one derived on the spot. Every book with an EPUB is
marked for the worker's offsets recompute by revision 091, and that recompute
derives the book's Locators along with its offsets.

Revision ID: 076
Revises: 075
"""

from collections.abc import Sequence

revision: str = "076"
down_revision: str | Sequence[str] | None = "075"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No-op: revision 091 has the worker derive what this used to."""


def downgrade() -> None:
    """No-op: derived data, dropped with its columns by 074's and 073's downgrades."""
