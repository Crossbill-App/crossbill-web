"""Migration 100 requires where a session stopped, and its device, only once every row has both.

The check runs on a table of the shape the migration finds, since the current
schema refuses a session without them.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("100_drop_session_range_columns.py")

reading_sessions = sa.Table(
    "reading_sessions",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("end_xpoint", sa.Text),
    sa.Column("end_offset", sa.Integer),
    sa.Column("end_locator", sa.JSON),
    sa.Column("device_id", sa.String(100)),
)

STOP = {
    "end_xpoint": "/body/DocFragment[1]/body/p[1]/text().0",
    "end_offset": 11,
    "end_locator": {"href": "OEBPS/chapter1.xhtml", "type": "application/xhtml+xml"},
    "device_id": "kobo-1",
}


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(reading_sessions) as connection:
        yield connection


def session(connection: sa.Connection, id: int, lacking: str | None = None) -> None:
    # SQL NULL, which a JSON column would otherwise store as the JSON value null.
    row = STOP | ({lacking: sa.null()} if lacking else {})
    connection.execute(reading_sessions.insert().values(id=id, **row))


@pytest.mark.parametrize("column", ["end_xpoint", "end_offset", "end_locator", "device_id"])
def test_a_reading_session_lacking_its_stop_or_device_stops_the_migration(
    connection: sa.Connection, column: str
) -> None:
    session(connection, 1)
    session(connection, 2, lacking=column)
    session(connection, 3)
    session(connection, 4, lacking=column)

    with pytest.raises(RuntimeError, match=rf"{column}: ids 2, 4\."):
        migration._require_stops(connection)


def test_a_locator_stored_as_json_null_stops_the_migration(connection: sa.Connection) -> None:
    session(connection, 1)
    connection.execute(reading_sessions.insert().values(id=2, **(STOP | {"end_locator": None})))

    with pytest.raises(RuntimeError, match=r"end_locator: ids 2\."):
        migration._require_stops(connection)


def test_reading_sessions_that_all_have_a_stop_and_a_device_let_the_migration_run(
    connection: sa.Connection,
) -> None:
    session(connection, 1)
    session(connection, 2)

    migration._require_stops(connection)
