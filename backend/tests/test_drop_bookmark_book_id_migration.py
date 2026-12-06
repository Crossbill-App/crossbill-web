"""Migration 103's downgrade gives every bookmark back the book of its highlight.

The fill runs on tables of the shape the downgrade finds, since the current schema
stores no book on a bookmark.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("103_bookmark_book_is_its_highlights.py")

metadata = sa.MetaData()
highlights = sa.Table(
    "highlights",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", sa.Integer, nullable=False),
)
bookmarks = sa.Table(
    "bookmarks",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("highlight_id", sa.ForeignKey("highlights.id"), nullable=False),
    sa.Column("book_id", sa.Integer),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(bookmarks) as connection:
        yield connection


def test_each_bookmark_gets_the_book_of_its_highlight(connection: sa.Connection) -> None:
    connection.execute(highlights.insert(), [{"id": 1, "book_id": 7}, {"id": 2, "book_id": 9}])
    connection.execute(
        bookmarks.insert(),
        [
            {"id": 10, "highlight_id": 2},
            {"id": 11, "highlight_id": 1},
            {"id": 12, "highlight_id": 2},
        ],
    )

    migration._fill_book_ids(connection)

    filled = connection.execute(sa.select(bookmarks.c.id, bookmarks.c.book_id).order_by("id"))
    assert filled.all() == [(10, 9), (11, 7), (12, 9)]
