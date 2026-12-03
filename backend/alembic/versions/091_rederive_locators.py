"""Derive the Locators of every highlight and reading session again

Until #1088 a stored Locator was made by ``xpoint-cfi``. ``crossbill-location``
writes one differently: ``text.highlight`` is the rendered text, with whitespace
collapsed and a newline between blocks, and ``locations.progression`` counts
characters by the offset rule. New rows are written that way already; this
rewrites the older ones, so that how a highlight draws does not depend on when
its row was written. A Locator is derived from the stored xpointers and the EPUB
and is never the authority on a position, so nothing is lost.

``web_reading_positions.locator`` is left as the browser sent it.

It runs the same backfill as migration 076, which also stores every book's
publication index again; that is the same derivation of the same file. The
failure policy, the late import and the ``autocommit_block`` are 076's, for the
reasons its docstring gives: a row this misses keeps its older Locator, which
still resolves, until its book's next KOReader sync.

Revision ID: 091
Revises: 090
"""

import asyncio
import logging
from collections.abc import Sequence

from alembic import context, op

revision: str = "091"
down_revision: str | Sequence[str] | None = "090"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

logger = logging.getLogger("alembic.readium_backfill")


def upgrade() -> None:
    """Rewrite the Locator of every highlight and reading session of a book with an EPUB."""
    if context.is_offline_mode():
        return
    with op.get_context().autocommit_block():
        _run()


def downgrade() -> None:
    """No-op: the older Locators cannot be made again, and the newer ones resolve."""


def _run() -> None:
    try:
        from src.infrastructure.web_reader.readium_backfill import (  # noqa: PLC0415
            run_readium_backfill,
        )

        report = asyncio.run(run_readium_backfill())
    except Exception:
        logger.exception(
            "Locator re-derivation skipped: highlights and reading sessions keep the "
            "Locators they have until their book's next KOReader sync"
        )
        return

    logger.info("Locator re-derivation finished: %s", report)
