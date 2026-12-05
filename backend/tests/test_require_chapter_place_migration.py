"""Migration 093 deletes the chapters without a place and ends each chapter's xpoints
where its text ends.

The statements run on a table of the shape the migration finds, since the current
schema refuses a chapter without a place.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import load_migration

migration = load_migration("093_require_chapter_place.py")

chapters = sa.Table(
    "chapters",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("book_id", sa.Integer, nullable=False),
    sa.Column("parent_id", sa.Integer),
    sa.Column("chapter_number", sa.Integer),
    sa.Column("start_xpoint", sa.Text),
    sa.Column("end_xpoint", sa.Text),
    sa.Column("start_offset", sa.Integer),
    sa.Column("end_offset", sa.Integer),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    engine = sa.create_engine("sqlite://")
    chapters.metadata.create_all(engine)
    with engine.connect() as connection:
        yield connection


def chapter(
    connection: sa.Connection,
    id: int,
    place: tuple[str, int, int] | None,
    parent_id: int | None = None,
    book_id: int = 1,
    xpoint_only: str | None = None,
) -> None:
    start_xpoint, start_offset, end_offset = place or (xpoint_only, None, None)
    connection.execute(
        chapters.insert().values(
            id=id,
            book_id=book_id,
            parent_id=parent_id,
            chapter_number=id,
            start_xpoint=start_xpoint,
            end_xpoint="stale",
            start_offset=start_offset,
            end_offset=end_offset,
        )
    )


def parents(connection: sa.Connection) -> dict[int, int | None]:
    rows = connection.execute(sa.select(chapters.c.id, chapters.c.parent_id))
    return {row.id: row.parent_id for row in rows}


def end_xpoints(connection: sa.Connection) -> dict[int, str | None]:
    rows = connection.execute(sa.select(chapters.c.id, chapters.c.end_xpoint))
    return {row.id: row.end_xpoint for row in rows}


def test_a_chapter_without_a_place_is_deleted_and_those_under_it_move_up(
    connection: sa.Connection,
) -> None:
    chapter(connection, 1, ("/a", 0, 10))
    chapter(connection, 2, ("/b", 10, 20), parent_id=3)
    chapter(connection, 3, None, parent_id=4, xpoint_only="/lost")
    chapter(connection, 4, None, parent_id=1)
    chapter(connection, 5, None)
    chapter(connection, 6, ("/c", 20, 30), parent_id=5)

    migration._delete_chapters_without_a_place(connection)

    assert parents(connection) == {1: None, 2: 1, 6: None}


def test_a_chapter_ends_at_the_first_chapter_that_starts_where_its_text_ends(
    connection: sa.Connection,
) -> None:
    chapter(connection, 1, ("/part", 0, 0))
    chapter(connection, 2, ("/part/h2", 0, 10))
    chapter(connection, 3, ("/late", 20, 30))
    chapter(connection, 4, ("/early", 10, 10))
    chapter(connection, 5, ("/early/h2", 10, 20))
    chapter(connection, 6, ("/other", 0, 10), book_id=2)

    connection.execute(migration.END_WHERE_THE_TEXT_ENDS)

    assert end_xpoints(connection) == {
        1: "/part",
        2: "/early",
        3: None,
        4: "/early",
        5: "/late",
        6: None,
    }
