"""Migration 106 turns the JSON nulls stored in highlights.locator into SQL NULL."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("106_highlight_locator_json_null_to_sql_null.py")

LOCATOR = {"href": "OEBPS/chapter1.xhtml", "locations": {"progression": 0.5}}

metadata = sa.MetaData()
highlights = sa.Table(
    "highlights",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("locator", sa.JSON),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(highlights) as connection:
        yield connection


def test_a_json_null_becomes_sql_null_and_a_stored_locator_is_kept(
    connection: sa.Connection,
) -> None:
    connection.execute(
        highlights.insert(),
        [
            {"id": 1, "locator": None},
            {"id": 2, "locator": LOCATOR},
            {"id": 3, "locator": sa.null()},
            {"id": 4, "locator": "null"},
        ],
    )
    is_sql_null = (
        sa.select(highlights.c.id).where(highlights.c.locator.is_(sa.null())).order_by("id")
    )
    assert connection.scalars(is_sql_null).all() == [3]

    migration._json_nulls_to_sql_null(connection)

    assert connection.scalars(is_sql_null).all() == [1, 3]
    kept = connection.execute(
        sa.select(highlights.c.id, highlights.c.locator).where(highlights.c.id.in_([2, 4]))
    )
    assert kept.all() == [(2, LOCATOR), (4, "null")]
