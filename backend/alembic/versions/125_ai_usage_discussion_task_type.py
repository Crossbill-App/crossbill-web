"""Store the AI usage of a discussion message under the task type "discussion"

Revision ID: 125
Revises: 124
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "125"
down_revision: str | Sequence[str] | None = "124"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    _rename_task_type(op.get_bind(), "chat", "discussion")


def downgrade() -> None:
    _rename_task_type(op.get_bind(), "discussion", "chat")


def _rename_task_type(connection: sa.Connection, old: str, new: str) -> None:
    connection.execute(
        sa.text("UPDATE ai_usage_records SET task_type = :new WHERE task_type = :old"),
        {"old": old, "new": new},
    )
