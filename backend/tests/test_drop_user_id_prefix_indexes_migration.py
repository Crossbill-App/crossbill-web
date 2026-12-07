"""Migration 111 drops the user_id indexes and its downgrade restores them."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.migrations import connection_to_schema, index_columns, load_migration

migration = load_migration("111_drop_user_id_prefix_indexes.py")

WIDER_INDEXES = {
    "ix_notes_user_id_created_at": ("notes", ["user_id", "created_at"]),
    "ix_flashcards_user_id_status_due": ("flashcards", ["user_id", "status", "due"]),
}


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    """Notes and flashcards with their user_id index and the wider index next to it."""
    metadata = sa.MetaData()
    for table in ("notes", "flashcards"):
        sa.Table(
            table,
            metadata,
            sa.Column("id", sa.Integer, primary_key=True),
            *(
                sa.Column(column, sa.Integer)
                for column in ("user_id", "created_at", "status", "due")
            ),
        )
    for name, (table, columns) in {**migration.REDUNDANT_INDEXES, **WIDER_INDEXES}.items():
        sa.Index(name, *(metadata.tables[table].c[column] for column in columns))
    with connection_to_schema(metadata) as connection:
        yield connection


def test_upgrade_drops_the_user_id_indexes_and_keeps_the_wider_ones(
    connection: sa.Connection,
) -> None:
    before = index_columns(connection)
    assert before == {
        "ix_notes_user_id": ["user_id"],
        "ix_flashcards_user_id": ["user_id"],
        **{name: columns for name, (_, columns) in WIDER_INDEXES.items()},
    }

    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()
        assert index_columns(connection).keys() == WIDER_INDEXES.keys()

        migration.downgrade()
        assert index_columns(connection) == before
