"""Migration 132 moves a Chapter Digest's questions between its JSON column and rows."""

from collections.abc import Iterator
from datetime import datetime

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
    sa.Column("generated_at", sa.DateTime),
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
    sa.Column("created_at", sa.DateTime),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(digests) as connection:
        yield connection


# Naive, as SQLite hands datetimes back without their time zone.
FIRST_DAY = datetime(2026, 1, 1)  # noqa: DTZ001
SECOND_DAY = datetime(2026, 1, 2)  # noqa: DTZ001


def _rows(connection: sa.Connection) -> list[tuple[int, int, str, str, str, datetime]]:
    query = sa.select(
        questions.c.chapter_digest_id,
        questions.c.position,
        questions.c.question,
        questions.c.answer,
        questions.c.user_answer,
        questions.c.created_at,
    ).order_by("chapter_digest_id", "position")
    return [tuple(row) for row in connection.execute(query)]


def test_each_question_becomes_a_row_in_its_order(connection: sa.Connection) -> None:
    connection.execute(
        digests.insert(),
        [
            {
                "id": 1,
                "generated_at": FIRST_DAY,
                "questions": [
                    {"question": "Why?", "answer": "Pride.", "user_answer": "Vanity."},
                    {"question": "How?", "answer": "Slowly."},
                ],
            },
            {"id": 2, "generated_at": FIRST_DAY, "questions": []},
            {
                "id": 3,
                "generated_at": SECOND_DAY,
                "questions": [{"question": "Who?", "answer": "Him.", "user_answer": None}],
            },
        ],
    )

    migration._move_questions_to_rows(connection)

    assert _rows(connection) == [
        (1, 0, "Why?", "Pride.", "Vanity.", FIRST_DAY),
        (1, 1, "How?", "Slowly.", "", FIRST_DAY),
        (3, 0, "Who?", "Him.", "", SECOND_DAY),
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

    stored = connection.execute(sa.select(digests.c.id, digests.c.questions).order_by("id")).all()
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
