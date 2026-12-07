"""Migration 109 drops the second index on each primary key and its downgrade restores it."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.migrations import load_migration

migration = load_migration("109_drop_duplicate_primary_key_indexes.py")


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    """A database where every table of the migration has its primary key indexed twice."""
    metadata = sa.MetaData()
    for table in migration.TABLES:
        sa.Table(table, metadata, sa.Column("id", sa.Integer, primary_key=True, index=True))
    engine = sa.create_engine("sqlite://")
    metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection


def _id_indexes(connection: sa.Connection) -> set[str]:
    inspector = sa.inspect(connection)
    return {
        index["name"]
        for table in inspector.get_table_names()
        for index in inspector.get_indexes(table)
        if index["column_names"] == ["id"] and index["name"] is not None
    }


def test_upgrade_drops_every_id_index_and_downgrade_restores_them(
    connection: sa.Connection,
) -> None:
    expected = {f"ix_{table}_id" for table in migration.TABLES}
    assert _id_indexes(connection) == expected

    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()
        assert _id_indexes(connection) == set()

        migration.downgrade()
        assert _id_indexes(connection) == expected
