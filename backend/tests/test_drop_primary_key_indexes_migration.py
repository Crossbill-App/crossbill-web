"""Migration 109 drops the indexes that only repeat a primary key and its downgrade restores them."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.migrations import load_migration

migration = load_migration("109_drop_duplicate_primary_key_indexes.py")

ID_INDEXES = {f"ix_{table}_id" for table in migration.TABLES}
LEADING_COLUMN_INDEXES = {
    f"ix_{table}_{key[0]}" for table, key in migration.ASSOCIATION_KEYS.items()
}
SECOND_COLUMN_INDEXES = {
    f"ix_{table}_{key[1]}" for table, key in migration.ASSOCIATION_KEYS.items()
}


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    """A database with every table of the migration, indexed as it is before the upgrade."""
    metadata = sa.MetaData()
    for table in migration.TABLES:
        sa.Table(table, metadata, sa.Column("id", sa.Integer, primary_key=True, index=True))
    for table, key in migration.ASSOCIATION_KEYS.items():
        sa.Table(
            table,
            metadata,
            *(sa.Column(column, sa.Integer, primary_key=True, index=True) for column in key),
        )
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection


def _indexes(connection: sa.Connection) -> set[str | None]:
    inspector = sa.inspect(connection)
    return {
        index["name"]
        for table in inspector.get_table_names()
        for index in inspector.get_indexes(table)
    }


def test_upgrade_drops_the_redundant_indexes_and_downgrade_restores_them(
    connection: sa.Connection,
) -> None:
    before = ID_INDEXES | LEADING_COLUMN_INDEXES | SECOND_COLUMN_INDEXES
    assert _indexes(connection) == before

    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()
        assert _indexes(connection) == SECOND_COLUMN_INDEXES

        migration.downgrade()
        assert _indexes(connection) == before
