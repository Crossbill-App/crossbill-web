"""Create analytics_consents: one row per User who has granted Analytics Consent

Revision ID: 130
Revises: 129
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "130"
down_revision: str | Sequence[str] | None = "129"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "analytics_consents",
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("granted_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("analytics_consents")
