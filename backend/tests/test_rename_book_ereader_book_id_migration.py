"""Migration 124 renames books.client_book_id to ereader_book_id."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy.exc import IntegrityError

from tests.migrations import connection_to, index_columns, load_migration

migration = load_migration("124_rename_book_client_book_id.py")

books = sa.Table(
    "books",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("user_id", sa.Integer, nullable=False),
    sa.Column("client_book_id", sa.String(255), nullable=True),
    sa.Index(
        "uq_book_client_book_id",
        "user_id",
        "client_book_id",
        unique=True,
        sqlite_where=sa.text("client_book_id IS NOT NULL"),
    ),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(books) as connection:
        connection.execute(
            books.insert(),
            [
                {"id": 1, "user_id": 1, "client_book_id": "5a1d"},
                {"id": 2, "user_id": 1, "client_book_id": None},
                {"id": 3, "user_id": 1, "client_book_id": None},
            ],
        )
        yield connection


def _ids(connection: sa.Connection, column: str) -> list[tuple[int, str | None]]:
    query = sa.select(sa.column("id"), sa.column(column)).select_from(sa.table("books"))
    return [(row[0], row[1]) for row in connection.execute(query.order_by("id"))]


def _insert(connection: sa.Connection, column: str, value: str | None) -> None:
    table = sa.table("books", sa.column("user_id"), sa.column(column))
    connection.execute(table.insert().values({"user_id": 1, column: value}))


def test_upgrade_keeps_every_ereader_book_id(connection: sa.Connection) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()

    assert _ids(connection, "ereader_book_id") == [(1, "5a1d"), (2, None), (3, None)]


def test_upgrade_keeps_an_ereader_book_id_unique_per_user_under_the_new_index_name(
    connection: sa.Connection,
) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()

    assert index_columns(connection) == {"uq_book_ereader_book_id": ["user_id", "ereader_book_id"]}
    _insert(connection, "ereader_book_id", None)
    with pytest.raises(IntegrityError):
        _insert(connection, "ereader_book_id", "5a1d")


def test_downgrade_puts_the_ids_and_index_back_under_the_old_names(
    connection: sa.Connection,
) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()
        migration.downgrade()

    assert _ids(connection, "client_book_id") == [(1, "5a1d"), (2, None), (3, None)]
    assert index_columns(connection) == {"uq_book_client_book_id": ["user_id", "client_book_id"]}
    _insert(connection, "client_book_id", None)
    with pytest.raises(IntegrityError):
        _insert(connection, "client_book_id", "5a1d")
