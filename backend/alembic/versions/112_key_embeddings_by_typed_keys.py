"""Key an embedding by its typed foreign key alone

content_type and content_id go, with the unique constraint on them and the check
that held them equal to the typed keys. Which of note_id, highlight_id and
digest_id is set now says what a row embeds: a check requires exactly one, and
each key's partial index becomes unique. Existing rows already have exactly one
key set, so every row is kept.

Downgrade restores content_type and content_id from the set key.

Revision ID: 112
Revises: 111
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "112"
down_revision: str | Sequence[str] | None = "111"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CONTENT_KEYS = {"note": "note_id", "highlight": "highlight_id", "digest": "digest_id"}

LOGICAL_KEY_UNIQUE = "uq_embeddings_content"
LOGICAL_KEY_CHECK = "ck_embeddings_one_typed_id"
CONTENT_KEY_CHECK = "ck_embeddings_one_content_key"


def upgrade() -> None:
    """Drop the polymorphic pair and make each typed key unique."""
    op.drop_constraint(LOGICAL_KEY_CHECK, "embeddings", type_="check")
    op.drop_constraint(LOGICAL_KEY_UNIQUE, "embeddings", type_="unique")
    op.drop_column("embeddings", "content_type")
    op.drop_column("embeddings", "content_id")
    op.create_check_constraint(
        CONTENT_KEY_CHECK,
        "embeddings",
        "(note_id IS NOT NULL AND highlight_id IS NULL AND digest_id IS NULL) OR "
        "(note_id IS NULL AND highlight_id IS NOT NULL AND digest_id IS NULL) OR "
        "(note_id IS NULL AND highlight_id IS NULL AND digest_id IS NOT NULL)",
    )
    _recreate_key_indexes(unique=True)


def downgrade() -> None:
    """Restore content_type and content_id from the set typed key."""
    _recreate_key_indexes(unique=False)
    op.drop_constraint(CONTENT_KEY_CHECK, "embeddings", type_="check")
    op.add_column("embeddings", sa.Column("content_type", sa.String(length=20), nullable=True))
    op.add_column("embeddings", sa.Column("content_id", sa.Integer(), nullable=True))
    _fill_content_type_and_id(op.get_bind())
    op.alter_column("embeddings", "content_type", existing_type=sa.String(20), nullable=False)
    op.alter_column("embeddings", "content_id", existing_type=sa.Integer(), nullable=False)
    op.create_unique_constraint(LOGICAL_KEY_UNIQUE, "embeddings", ["content_type", "content_id"])
    op.create_check_constraint(
        LOGICAL_KEY_CHECK,
        "embeddings",
        "(content_type = 'note' AND note_id IS NOT NULL AND note_id = content_id "
        "AND highlight_id IS NULL AND digest_id IS NULL) OR "
        "(content_type = 'highlight' AND highlight_id IS NOT NULL "
        "AND highlight_id = content_id "
        "AND note_id IS NULL AND digest_id IS NULL) OR "
        "(content_type = 'digest' AND digest_id IS NOT NULL AND digest_id = content_id "
        "AND note_id IS NULL AND highlight_id IS NULL)",
    )


def _recreate_key_indexes(*, unique: bool) -> None:
    for column in CONTENT_KEYS.values():
        name = f"ix_embeddings_{column}"
        op.drop_index(name, table_name="embeddings")
        op.create_index(
            name,
            "embeddings",
            [column],
            unique=unique,
            postgresql_where=sa.text(f"{column} IS NOT NULL"),
        )


def _fill_content_type_and_id(connection: sa.Connection) -> None:
    keys = {content_type: sa.column(column) for content_type, column in CONTENT_KEYS.items()}
    embeddings = sa.table(
        "embeddings", sa.column("content_type"), sa.column("content_id"), *keys.values()
    )
    connection.execute(
        embeddings.update().values(
            content_type=sa.case(
                *((key.is_not(None), content_type) for content_type, key in keys.items())
            ),
            content_id=sa.func.coalesce(*keys.values()),
        )
    )
