"""Migration 114 gives each highlight the colour and drawing style of its style row."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.migrations import connection_to, load_migration

migration = load_migration("114_highlight_colour_and_drawing_style.py")

metadata = sa.MetaData()
styles = sa.Table(
    "highlight_styles",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("device_color", sa.String(50)),
    sa.Column("device_style", sa.String(50)),
)
highlights = sa.Table(
    "highlights",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("highlight_style_id", sa.Integer),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(highlights) as connection:
        yield connection


def _drawn(connection: sa.Connection) -> list[tuple[int, str, str]]:
    rows = connection.execute(
        sa.text("SELECT id, color, drawing_style FROM highlights ORDER BY id")
    )
    return [tuple(row) for row in rows]


def test_upgrade_draws_each_highlight_as_its_style_row_says(connection: sa.Connection) -> None:
    connection.execute(
        styles.insert(),
        [
            {"id": 1, "device_color": "yellow", "device_style": "underscore"},
            {"id": 2, "device_color": "red", "device_style": None},
            {"id": 3, "device_color": None, "device_style": "strikeout"},
            {"id": 4, "device_color": None, "device_style": None},
        ],
    )
    connection.execute(
        highlights.insert(),
        [
            {"id": 10, "highlight_style_id": 1},
            {"id": 11, "highlight_style_id": 1},
            {"id": 12, "highlight_style_id": 2},
            {"id": 13, "highlight_style_id": 3},
            {"id": 14, "highlight_style_id": 4},
            {"id": 15, "highlight_style_id": None},
        ],
    )

    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()

    assert _drawn(connection) == [
        (10, "yellow", "underscore"),
        (11, "yellow", "underscore"),
        (12, "red", "lighten"),
        (13, "gray", "strikeout"),
        (14, "gray", "lighten"),
        (15, "gray", "lighten"),
    ]


def test_a_row_inserted_after_the_upgrade_without_a_colour_takes_the_defaults(
    connection: sa.Connection,
) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()

    connection.execute(sa.text("INSERT INTO highlights (id) VALUES (1)"))

    assert _drawn(connection) == [(1, "gray", "lighten")]
