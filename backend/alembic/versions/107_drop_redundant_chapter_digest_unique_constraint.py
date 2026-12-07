"""Drop the unique constraint that doubles the unique index on chapter_digests.chapter_id

Migration 038 created the table with both a unique constraint and a unique index on
chapter_id. The index, which the model declares, stays and keeps a chapter to one
digest; the constraint enforced the same rule a second time.

Downgrade restores the constraint.

Revision ID: 107
Revises: 106
"""

from collections.abc import Sequence

from alembic import op

revision: str = "107"
down_revision: str | Sequence[str] | None = "106"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REDUNDANT_CONSTRAINT = "chapter_digests_chapter_id_key"


def upgrade() -> None:
    op.drop_constraint(REDUNDANT_CONSTRAINT, "chapter_digests", type_="unique")


def downgrade() -> None:
    op.create_unique_constraint(REDUNDANT_CONSTRAINT, "chapter_digests", ["chapter_id"])
