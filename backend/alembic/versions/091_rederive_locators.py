"""Derive the Locators of every highlight and reading session again

Until #1088 a stored Locator was made by ``xpoint-cfi``. ``crossbill-location``
writes one differently: ``text.highlight`` is the rendered text, with whitespace
collapsed and a newline between blocks, and ``locations.progression`` counts
characters by the offset rule. Until #1094 this revision rewrote the older
Locators by running the Readium backfill, so a database already past it had them
rewritten then.

It now does nothing. Revision 094 marks every book with an EPUB for the worker's
offsets recompute, which derives the book's Locators again along with its
offsets. It runs after 092, which attributes highlights only in books a rule has
counted.

Revision ID: 091
Revises: 090
"""

from collections.abc import Sequence

revision: str = "091"
down_revision: str | Sequence[str] | None = "090"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """No-op: revision 094 has the worker derive what this used to."""


def downgrade() -> None:
    """No-op: the older Locators cannot be made again, and the newer ones resolve."""
