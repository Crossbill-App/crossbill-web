"""Create analytics_events: what Users with Analytics Consent did in the web app

Revision ID: 131
Revises: 130
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "131"
down_revision: str | Sequence[str] | None = "130"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "analytics_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("analytics_consents.user_id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(50), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("form_factor", sa.String(20), nullable=False),
        sa.Column("viewport_width", sa.Integer(), nullable=False),
        sa.Column("viewport_height", sa.Integer(), nullable=False),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column(
            "book_id",
            sa.Integer(),
            sa.ForeignKey("books.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "chapter_id",
            sa.Integer(),
            sa.ForeignKey("chapters.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.CheckConstraint(
            "form_factor IN ('phone', 'tablet', 'desktop')",
            name="ck_analytics_events_form_factor",
        ),
        sa.CheckConstraint(
            "viewport_width > 0 AND viewport_height > 0",
            name="ck_analytics_events_viewport_positive",
        ),
    )
    op.create_index(
        "ix_analytics_events_user_id_received_at", "analytics_events", ["user_id", "received_at"]
    )
    op.create_index("ix_analytics_events_book_id", "analytics_events", ["book_id"])
    op.create_index("ix_analytics_events_chapter_id", "analytics_events", ["chapter_id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("analytics_events")
