"""Store ai_chat_sessions.message_history as jsonb

Migration 045 created the column as json, the last json column beside the jsonb
ones. The history is only read and written whole, so nothing depends on the
stored text. SQLite has one JSON type, so only Postgres changes.

Downgrade makes it json again.

Revision ID: 110
Revises: 109
"""

from collections.abc import Sequence

from alembic import op

revision: str = "110"
down_revision: str | Sequence[str] | None = "109"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _retype("jsonb")


def downgrade() -> None:
    _retype("json")


def _retype(json_type: str) -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute(
        "ALTER TABLE ai_chat_sessions ALTER COLUMN message_history "
        f"TYPE {json_type} USING message_history::{json_type}"
    )
