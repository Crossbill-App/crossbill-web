"""Store job_batches.job_keys as jsonb

Migration 049 created the column as json, the only json column beside the jsonb
ones, while the model declared jsonb. The column becomes jsonb and keeps its
empty-list default. SQLite has one JSON type, so only Postgres changes.

Downgrade makes it json again.

Revision ID: 108
Revises: 107
"""

from collections.abc import Sequence

from alembic import op

revision: str = "108"
down_revision: str | Sequence[str] | None = "107"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _retype("jsonb")


def downgrade() -> None:
    _retype("json")


def _retype(json_type: str) -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    # Postgres will not cast the old default to the new type, so it is dropped and set again.
    op.execute("ALTER TABLE job_batches ALTER COLUMN job_keys DROP DEFAULT")
    op.execute(
        f"ALTER TABLE job_batches ALTER COLUMN job_keys TYPE {json_type} USING job_keys::{json_type}"
    )
    op.execute("ALTER TABLE job_batches ALTER COLUMN job_keys SET DEFAULT '[]'")
