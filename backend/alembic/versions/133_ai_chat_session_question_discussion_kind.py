"""Allow the question_discussion kind of AI Chat Session

Revision ID: 133
Revises: 132
"""

from collections.abc import Sequence

from alembic import op

revision: str = "133"
down_revision: str | Sequence[str] | None = "132"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KIND_CHECK = "ck_ai_chat_sessions_kind"


def upgrade() -> None:
    """Widen the kind check to quiz, discussion and question_discussion."""
    _replace_kind_check("session_type IN ('quiz', 'discussion', 'question_discussion')")


def downgrade() -> None:
    """Drop the question discussions, then narrow the kind check to quiz and discussion."""
    op.execute("DELETE FROM ai_chat_sessions WHERE session_type = 'question_discussion'")
    _replace_kind_check("session_type IN ('quiz', 'discussion')")


def _replace_kind_check(condition: str) -> None:
    op.drop_constraint(KIND_CHECK, "ai_chat_sessions", type_="check")
    op.create_check_constraint(KIND_CHECK, "ai_chat_sessions", condition)
