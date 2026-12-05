"""Migration 095 requires the EPUB file and its length only once every book has both.

The check runs on a table of the shape the migration finds, since the current
schema refuses a book without either.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("095_require_epub_and_length.py")

books = sa.Table(
    "books",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("ebook_file", sa.String(500)),
    sa.Column("total_characters", sa.Integer),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(books) as connection:
        yield connection


def book(
    connection: sa.Connection, id: int, ebook_file: str | None, total_characters: int | None
) -> None:
    connection.execute(
        books.insert().values(id=id, ebook_file=ebook_file, total_characters=total_characters)
    )


def test_a_book_without_an_epub_file_stops_the_migration(connection: sa.Connection) -> None:
    book(connection, 1, "whole.epub", 100)
    book(connection, 2, None, None)
    book(connection, 3, None, 100)

    with pytest.raises(RuntimeError, match=r"no EPUB file: book ids 2, 3\.") as refusal:
        migration._require_epub_and_length(connection)

    assert "never counted" not in str(refusal.value)


def test_a_book_whose_length_was_never_counted_stops_the_migration_until_recomputed(
    connection: sa.Connection,
) -> None:
    book(connection, 1, "whole.epub", 100)
    book(connection, 2, "uncounted.epub", None)

    with pytest.raises(RuntimeError, match=r"never counted: book ids 2\.") as refusal:
        migration._require_epub_and_length(connection)

    assert "no EPUB file" not in str(refusal.value)


def test_a_library_where_every_book_has_its_epub_and_length_lets_the_migration_run(
    connection: sa.Connection,
) -> None:
    book(connection, 1, "whole.epub", 100)
    book(connection, 2, "empty.epub", 0)

    migration._require_epub_and_length(connection)
