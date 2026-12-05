"""Give the reading sessions synced without Page Views since 097 one each

A KOReader plugin older than 0.17.0 sent sessions without Page Views until the
server started refusing it. This runs 097's fill again for those sessions, by
the same rules and with the same refusal.

Revision ID: 098
Revises: 097
"""

import importlib.util
from collections.abc import Callable, Sequence
from pathlib import Path

import sqlalchemy as sa

from alembic import op

revision: str = "098"
down_revision: str | Sequence[str] | None = "097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _fill_of_097() -> Callable[[sa.Connection], None]:
    # alembic/versions is not a package, so 097 is loaded from its path.
    path = Path(__file__).with_name("097_synthesize_page_views.py")
    spec = importlib.util.spec_from_file_location(path.stem, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module._synthesize_page_views


def synthesize_page_views(connection: sa.Connection) -> None:
    _fill_of_097()(connection)


def upgrade() -> None:
    synthesize_page_views(op.get_bind())


def downgrade() -> None:
    """No-op: nothing tells the synthesized Page Views from recorded ones."""
