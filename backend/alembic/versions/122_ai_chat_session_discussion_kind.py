"""Store the open flow of an AI Chat Session as "discussion", and allow only the two kinds

Revision ID: 122
Revises: 119
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "122"
down_revision: str | Sequence[str] | None = "119"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KIND_CHECK = "ck_ai_chat_sessions_kind"


def upgrade() -> None:
    """Rename the stored kind, then refuse any kind but quiz and discussion."""
    _rename_kind(op.get_bind(), "chat", "discussion")
    op.create_check_constraint(
        KIND_CHECK, "ai_chat_sessions", "session_type IN ('quiz', 'discussion')"
    )


def downgrade() -> None:
    """Drop the check, then restore the old stored kind."""
    op.drop_constraint(KIND_CHECK, "ai_chat_sessions", type_="check")
    _rename_kind(op.get_bind(), "discussion", "chat")


def _rename_kind(connection: sa.Connection, old: str, new: str) -> None:
    connection.execute(
        sa.text("UPDATE ai_chat_sessions SET session_type = :new WHERE session_type = :old"),
        {"old": old, "new": new},
    )
