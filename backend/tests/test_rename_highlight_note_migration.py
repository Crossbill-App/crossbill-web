"""Migration 123 renames highlights.koreader_note to highlight_note."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations

from tests.migrations import connection_to, load_migration

migration = load_migration("123_rename_highlight_koreader_note.py")

highlights = sa.Table(
    "highlights",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("koreader_note", sa.Text, nullable=True),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(highlights) as connection:
        connection.execute(
            highlights.insert(),
            [{"id": 1, "koreader_note": "Come back to this"}, {"id": 2, "koreader_note": None}],
        )
        yield connection


def _notes(connection: sa.Connection, column: str) -> list[tuple[int, str | None]]:
    query = sa.select(sa.column("id"), sa.column(column)).select_from(sa.table("highlights"))
    return [(row[0], row[1]) for row in connection.execute(query.order_by("id"))]


def test_upgrade_keeps_every_highlight_note(connection: sa.Connection) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()

    assert _notes(connection, "highlight_note") == [(1, "Come back to this"), (2, None)]


def test_downgrade_puts_the_notes_back_under_the_old_name(connection: sa.Connection) -> None:
    with Operations.context(MigrationContext.configure(connection)):
        migration.upgrade()
        migration.downgrade()

    assert _notes(connection, "koreader_note") == [(1, "Come back to this"), (2, None)]
