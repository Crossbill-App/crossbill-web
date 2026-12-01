"""Recompute every stored Character Offset with crossbill-location

Book lengths, chapter starts, Page Views, highlights, reading sessions and web
reading positions all hold offsets, and the rows written before this revision
were counted by a different rule than the one the app writes them with now. This
recomputes every one of them, for every book of every user, from the book's EPUB
and the row's xpoints. An xpoint that does not resolve stores NULL, and a Page View
that does not resolve is deleted, since its offsets cannot be NULL.

The work lives in ``MigrateStoredOffsetsUseCase``, reached through one
infrastructure entry point and imported inside ``_run``: Alembic loads every file
in ``alembic/versions`` to build its revision graph.

Failure policy: everything or nothing. The run is one database transaction,
committed once after the last book; any failure rolls it back and fails the
upgrade, so the new version does not start. The offsets of both rules share the
same columns and nothing records which rule wrote a row, so a partial run would
leave the two rules mixed with no way to tell them apart. A book whose EPUB is
missing or unreadable is such a failure: its owner deletes the book and deploys
again.

The run opens a connection of its own to the database Alembic is connected to,
whatever the app's settings name; the book files still come from the settings. It
happens inside ``autocommit_block`` because that connection cannot see the DDL of
the revisions before this one until Alembic's transaction commits. The block
commits it first, by documented design. Offline mode only writes SQL, which cannot
express the recomputation, so it skips it.

Revision ID: 086
Revises: 085
"""

import asyncio
import logging
from collections.abc import Sequence

from alembic import context, op

revision: str = "086"
down_revision: str | Sequence[str] | None = "085"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# alembic.ini puts the root logger at WARNING and the ``alembic`` one at INFO,
# so a child of it is what shows up in the deploy log.
logger = logging.getLogger("alembic.stored_offsets")


def upgrade() -> None:
    """Recompute the Character Offsets of every book's rows from its EPUB."""
    if context.is_offline_mode():
        return
    url = op.get_bind().engine.url
    # The bare backend name, so the app swaps in its own async driver.
    database_url = url.set(drivername=url.get_backend_name()).render_as_string(hide_password=False)
    with op.get_context().autocommit_block():
        _run(database_url)


def downgrade() -> None:
    """No-op: offsets are derived data, and the previous rule's numbers cannot be restored."""


def _run(database_url: str) -> None:
    from src.infrastructure.library.migrations.stored_offsets_migration import (  # noqa: PLC0415
        run_stored_offsets_migration,
    )

    report = asyncio.run(run_stored_offsets_migration(database_url))
    logger.info("Stored Character Offsets recomputed: %s", report)
