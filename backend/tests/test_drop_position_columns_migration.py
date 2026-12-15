"""Migration 089 drops the Position columns only once every Character Offset is counted.

The check runs on tables of the shape the migration finds, since the current
schema names the EPUB file column differently.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to_schema, load_migration

migration = load_migration("089_drop_position_columns.py")

metadata = sa.MetaData()
books = sa.Table(
    "books",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("ebook_file", sa.String(500)),
    sa.Column("offsets_version", sa.Integer),
)
sa.Table(
    "highlights",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", sa.Integer),
    sa.Column("start_offset", sa.Integer),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to_schema(metadata) as connection:
        yield connection


def epub_book(connection: sa.Connection, id: int, offsets_version: int | None) -> None:
    connection.execute(
        books.insert().values(id=id, ebook_file="book.epub", offsets_version=offsets_version)
    )


def test_a_book_whose_epub_no_rule_has_counted_stops_the_migration(
    connection: sa.Connection,
) -> None:
    epub_book(connection, 1, offsets_version=1)
    epub_book(connection, 2, offsets_version=None)

    with pytest.raises(RuntimeError, match=r"book ids 2\. Deploy release v0\.36\.0"):
        migration._require_counted_offsets(connection)


def test_a_library_counted_by_any_rule_lets_the_migration_run(connection: sa.Connection) -> None:
    epub_book(connection, 1, offsets_version=1)
    epub_book(connection, 2, offsets_version=2)

    migration._require_counted_offsets(connection)
