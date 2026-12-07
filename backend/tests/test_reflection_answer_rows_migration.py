"""Migration 113 moves a Book Reflection's answers between columns and rows keyed by question."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("113_reflection_answers_as_rows.py")

metadata = sa.MetaData()
reflections = sa.Table(
    "book_reflections",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    *(sa.Column(f"{question}_note_id", sa.Integer) for question in migration.QUESTIONS),
)
reflection_notes = sa.Table(
    "book_reflection_notes",
    metadata,
    sa.Column("book_reflection_id", sa.Integer, primary_key=True),
    sa.Column("note_id", sa.Integer, primary_key=True),
    sa.Column("question", sa.String(20)),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(reflections) as connection:
        yield connection


def _rows(connection: sa.Connection) -> list[tuple[int, int, str | None]]:
    query = sa.select(
        reflection_notes.c.book_reflection_id,
        reflection_notes.c.note_id,
        reflection_notes.c.question,
    ).order_by("book_reflection_id", "note_id")
    return [tuple(row) for row in connection.execute(query)]


def _answer_columns(connection: sa.Connection) -> list[tuple[int | None, ...]]:
    return [tuple(row) for row in connection.execute(sa.select(reflections).order_by("id"))]


def test_each_answer_becomes_a_row_keyed_by_its_question(connection: sa.Connection) -> None:
    connection.execute(
        reflections.insert(),
        [
            {
                "id": 1,
                "what_is_it_about_note_id": 10,
                "what_does_it_say_note_id": None,
                "do_i_agree_note_id": 12,
                "so_what_note_id": 13,
            },
            {
                "id": 2,
                "what_is_it_about_note_id": None,
                "what_does_it_say_note_id": 20,
                "do_i_agree_note_id": None,
                "so_what_note_id": None,
            },
        ],
    )
    connection.execute(
        reflection_notes.insert(), [{"book_reflection_id": 1, "note_id": 11, "question": None}]
    )

    migration._move_answers_to_rows(connection)

    assert _rows(connection) == [
        (1, 10, "what_is_it_about"),
        (1, 11, None),
        (1, 12, "do_i_agree"),
        (1, 13, "so_what"),
        (2, 20, "what_does_it_say"),
    ]


def test_a_note_also_linked_stays_only_as_the_answer(connection: sa.Connection) -> None:
    connection.execute(reflections.insert(), [{"id": 1, "so_what_note_id": 10}])
    connection.execute(
        reflection_notes.insert(), [{"book_reflection_id": 1, "note_id": 10, "question": None}]
    )

    migration._move_answers_to_rows(connection)

    assert _rows(connection) == [(1, 10, "so_what")]


def test_a_note_answering_two_questions_stays_with_the_earlier_one(
    connection: sa.Connection,
) -> None:
    connection.execute(
        reflections.insert(),
        [{"id": 1, "what_does_it_say_note_id": 10, "so_what_note_id": 10}],
    )

    migration._move_answers_to_rows(connection)

    assert _rows(connection) == [(1, 10, "what_does_it_say")]


def test_downgrade_moves_answer_rows_back_to_their_columns(connection: sa.Connection) -> None:
    connection.execute(reflections.insert(), [{"id": 1}, {"id": 2}])
    connection.execute(
        reflection_notes.insert(),
        [
            {"book_reflection_id": 1, "note_id": 10, "question": "what_is_it_about"},
            {"book_reflection_id": 1, "note_id": 11, "question": None},
            {"book_reflection_id": 1, "note_id": 13, "question": "so_what"},
            {"book_reflection_id": 2, "note_id": 21, "question": "do_i_agree"},
        ],
    )

    migration._move_answers_to_columns(connection)

    assert _answer_columns(connection) == [(1, 10, None, None, 13), (2, None, None, 21, None)]
    assert _rows(connection) == [(1, 11, None)]
