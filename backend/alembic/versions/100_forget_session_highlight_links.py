"""Delete every link between a reading session and a highlight

A session links the highlights on its Page Views when it is stored. The stored
links are not rebuilt that way: exact links for old sessions are not needed.

Revision ID: 100
Revises: 098
"""

from collections.abc import Sequence

from alembic import op

revision: str = "100"
down_revision: str | Sequence[str] | None = "098"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("DELETE FROM reading_session_highlights")


def downgrade() -> None:
    """The deleted links cannot be restored."""
