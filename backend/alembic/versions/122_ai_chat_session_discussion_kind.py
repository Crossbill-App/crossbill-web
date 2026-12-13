"""Store the open flow of an AI Chat Session as "discussion"

Revision ID: 122
Revises: 119
"""

from collections.abc import Sequence

from alembic import op

revision: str = "122"
down_revision: str | Sequence[str] | None = "119"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "UPDATE ai_chat_sessions SET session_type = 'discussion' WHERE session_type = 'chat'"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "UPDATE ai_chat_sessions SET session_type = 'chat' WHERE session_type = 'discussion'"
    )
