"""Migration 109 drops the redundant indexes and its downgrade restores them."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.migrations import load_migration

migration = load_migration("109_drop_duplicate_primary_key_indexes.py")

SECOND_COLUMN_INDEXES = {
    f"ix_{table}_{key[1]}" for table, key in migration.ASSOCIATION_KEYS.items()
}
UNIQUE_CONSTRAINTS = {
    (table, constraint) for table, _, constraint in migration.UNIQUE_PREFIX_INDEXES.values()
}


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    """A database with every table of the migration, indexed as it is before the upgrade."""
    metadata = sa.MetaData()
    for table in migration.TABLES:
        constrained = sorted({c for t, key in UNIQUE_CONSTRAINTS if t == table for c in key})
        sa.Table(
            table,
            metadata,
            sa.Column("id", sa.Integer, primary_key=True, index=True),
            *(sa.Column(column, sa.Integer) for column in constrained),
            *(sa.UniqueConstraint(*key) for t, key in UNIQUE_CONSTRAINTS if t == table),
        )
    for name, (table, columns, _) in migration.UNIQUE_PREFIX_INDEXES.items():
        sa.Index(name, *(metadata.tables[table].c[column] for column in columns))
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


def _indexes(connection: sa.Connection) -> dict[str | None, list[str | None]]:
    inspector = sa.inspect(connection)
    return {
        index["name"]: index["column_names"]
        for table in inspector.get_table_names()
        for index in inspector.get_indexes(table)
    }


def test_upgrade_drops_the_redundant_indexes_and_downgrade_restores_them(
    connection: sa.Connection,
) -> None:
    before = _indexes(connection)
    redundant = {name: list(columns) for name, (_, columns) in migration.REDUNDANT_INDEXES.items()}
    assert len(redundant) == 29
    assert before.keys() == redundant.keys() | SECOND_COLUMN_INDEXES
    assert redundant.items() <= before.items()

    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()
        assert _indexes(connection).keys() == SECOND_COLUMN_INDEXES

        migration.downgrade()
        assert _indexes(connection) == before
