"""Migration 105's upgrade leaves each highlight its oldest bookmark."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("105_one_bookmark_per_highlight.py")

bookmarks = sa.Table(
    "bookmarks",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("highlight_id", sa.Integer, nullable=False),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(bookmarks) as connection:
        yield connection


def test_only_the_oldest_bookmark_of_a_highlight_stays(connection: sa.Connection) -> None:
    connection.execute(
        bookmarks.insert(),
        [
            {"id": 10, "highlight_id": 2},
            {"id": 11, "highlight_id": 1},
            {"id": 12, "highlight_id": 2},
            {"id": 13, "highlight_id": 2},
            {"id": 14, "highlight_id": 3},
        ],
    )

    migration._delete_duplicates(connection)

    kept = connection.execute(sa.select(bookmarks.c.id, bookmarks.c.highlight_id).order_by("id"))
    assert kept.all() == [(10, 2), (11, 1), (14, 3)]
