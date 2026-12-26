"""Migration 135 turns bookmarks into Stars, and its downgrade turns them back."""

from collections.abc import Iterator
from datetime import datetime

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("135_highlight_stars_replace_bookmarks.py")

metadata = sa.MetaData()
highlights = sa.Table(
    "highlights",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("starred_at", sa.DateTime(timezone=True)),
)
bookmarks = sa.Table(
    "bookmarks",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("highlight_id", sa.ForeignKey("highlights.id"), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
)

MARCH = datetime(2025, 3, 1, 12, 0)  # noqa: DTZ001 - SQLite stores no offset
APRIL = datetime(2025, 4, 1, 12, 0)  # noqa: DTZ001


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(bookmarks) as connection:
        yield connection


def test_a_bookmarked_highlight_is_starred_since_it_was_bookmarked(
    connection: sa.Connection,
) -> None:
    connection.execute(highlights.insert(), [{"id": 1}, {"id": 2}, {"id": 3}])
    connection.execute(
        bookmarks.insert(),
        [{"highlight_id": 3, "created_at": MARCH}, {"highlight_id": 1, "created_at": APRIL}],
    )

    migration._star_bookmarked_highlights(connection)

    stars = connection.execute(sa.select(highlights).order_by("id"))
    assert stars.all() == [(1, APRIL), (2, None), (3, MARCH)]


def test_the_downgrade_bookmarks_each_starred_highlight(connection: sa.Connection) -> None:
    connection.execute(
        highlights.insert(),
        [{"id": 1, "starred_at": APRIL}, {"id": 2, "starred_at": None}],
    )

    migration._bookmark_starred_highlights(connection)

    restored = connection.execute(sa.select(bookmarks.c.highlight_id, bookmarks.c.created_at))
    assert restored.all() == [(1, APRIL)]
