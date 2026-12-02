"""Drop the Locator source hashes and the Locator confidence

A book's EPUB is never replaced by a different file, so a stored Locator always
describes the file the book holds and needs no digest to say so. Nothing reads
the confidence a browser-made highlight resolved at.

Downgrade restores the columns nullable; their values cannot be recovered.

Revision ID: 090
Revises: 089
"""

from collections.abc import Sequence
from typing import Any

import sqlalchemy as sa

from alembic import op

revision: str = "090"
down_revision: str | Sequence[str] | None = "089"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

DROPPED_COLUMNS: tuple[tuple[str, str, sa.types.TypeEngine[Any]], ...] = (
    ("highlights", "locator_confidence", sa.SmallInteger()),
    ("highlights", "locator_source_hash", sa.String(64)),
    ("reading_sessions", "locator_source_hash", sa.String(64)),
    ("web_reading_positions", "locator_source_hash", sa.String(64)),
)


def upgrade() -> None:
    """Drop the source hashes and the confidence."""
    for table, column, _ in DROPPED_COLUMNS:
        op.drop_column(table, column)


def downgrade() -> None:
    """Restore the dropped columns empty."""
    for table, column, column_type in DROPPED_COLUMNS:
        op.add_column(table, sa.Column(column, column_type, nullable=True))
