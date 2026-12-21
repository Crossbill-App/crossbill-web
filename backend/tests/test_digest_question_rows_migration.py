"""Migration 132 moves a Chapter Digest's questions between its JSON column and rows."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("132_digest_questions_as_rows.py")

metadata = sa.MetaData()
digests = sa.Table(
    "chapter_digests",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("questions", sa.JSON),
)
questions = sa.Table(
    "chapter_digest_questions",
    metadata,
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("chapter_digest_id", sa.Integer),
    sa.Column("position", sa.Integer),
    sa.Column("question", sa.Text),
    sa.Column("answer", sa.Text),
    sa.Column("user_answer", sa.Text),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(digests) as connection:
        yield connection


def _rows(connection: sa.Connection) -> list[tuple[int, int, str, str, str]]:
    query = sa.select(
        questions.c.chapter_digest_id,
        questions.c.position,
        questions.c.question,
        questions.c.answer,
        questions.c.user_answer,
    ).order_by("chapter_digest_id", "position")
    return [tuple(row) for row in connection.execute(query)]


def test_each_question_becomes_a_row_in_its_order(connection: sa.Connection) -> None:
    connection.execute(
        digests.insert(),
        [
            {
                "id": 1,
                "questions": [
                    {"question": "Why?", "answer": "Pride.", "user_answer": "Vanity."},
                    {"question": "How?", "answer": "Slowly."},
                ],
            },
            {"id": 2, "questions": []},
            {"id": 3, "questions": [{"question": "Who?", "answer": "Him.", "user_answer": None}]},
        ],
    )

    migration._move_questions_to_rows(connection)

    assert _rows(connection) == [
        (1, 0, "Why?", "Pride.", "Vanity."),
        (1, 1, "How?", "Slowly.", ""),
        (3, 0, "Who?", "Him.", ""),
    ]


def test_downgrade_moves_the_rows_back_into_the_column(connection: sa.Connection) -> None:
    connection.execute(digests.insert(), [{"id": 1, "questions": []}, {"id": 2, "questions": []}])
    connection.execute(
        questions.insert(),
        [
            {
                "chapter_digest_id": 1,
                "position": 1,
                "question": "How?",
                "answer": "Slowly.",
                "user_answer": "",
            },
            {
                "chapter_digest_id": 1,
                "position": 0,
                "question": "Why?",
                "answer": "Pride.",
                "user_answer": "Vanity.",
            },
        ],
    )

    migration._move_questions_to_json(connection)

    stored = connection.execute(sa.select(digests).order_by("id")).all()
    assert [tuple(row) for row in stored] == [
        (
            1,
            [
                {"question": "Why?", "answer": "Pride.", "user_answer": "Vanity."},
                {"question": "How?", "answer": "Slowly.", "user_answer": ""},
            ],
        ),
        (2, []),
    ]
