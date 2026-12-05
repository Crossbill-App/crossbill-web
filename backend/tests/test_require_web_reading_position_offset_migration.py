"""Migration 096 requires the offset of a web reading position only once every row has one.

The check runs on a table of the shape the migration finds, since the current
schema refuses a position without an offset.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("096_require_web_reading_position_offset.py")

web_reading_positions = sa.Table(
    "web_reading_positions",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("offset", sa.Integer),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(web_reading_positions) as connection:
        yield connection


def position(connection: sa.Connection, id: int, offset: int | None) -> None:
    connection.execute(web_reading_positions.insert().values(id=id, offset=offset))


def test_a_position_without_an_offset_stops_the_migration(connection: sa.Connection) -> None:
    position(connection, 1, 136)
    position(connection, 2, None)
    position(connection, 3, None)

    with pytest.raises(RuntimeError, match=r"no offset: ids 2, 3\."):
        migration._require_offsets(connection)


def test_positions_that_all_have_an_offset_let_the_migration_run(
    connection: sa.Connection,
) -> None:
    position(connection, 1, 136)
    position(connection, 2, 0)

    migration._require_offsets(connection)
