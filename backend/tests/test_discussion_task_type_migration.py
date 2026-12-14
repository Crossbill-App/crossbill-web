"""Migration 125 stores the AI usage of a discussion message as "discussion", not "chat"."""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("125_ai_usage_discussion_task_type.py")

ai_usage_records = sa.Table(
    "ai_usage_records",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("task_type", sa.String(50), nullable=False),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(ai_usage_records) as connection:
        connection.execute(
            ai_usage_records.insert(),
            [
                {"id": 1, "task_type": "chat"},
                {"id": 2, "task_type": "quiz"},
                {"id": 3, "task_type": "digest"},
                {"id": 4, "task_type": "chat"},
            ],
        )
        yield connection


def task_types(connection: sa.Connection) -> list[tuple[int, str]]:
    rows = connection.execute(
        sa.select(ai_usage_records.c.id, ai_usage_records.c.task_type).order_by(
            ai_usage_records.c.id
        )
    )
    return [tuple(row) for row in rows]


def test_upgrade_turns_every_chat_usage_into_discussion_usage_and_leaves_the_rest(
    connection: sa.Connection,
) -> None:
    migration._rename_task_type(connection, "chat", "discussion")

    assert task_types(connection) == [
        (1, "discussion"),
        (2, "quiz"),
        (3, "digest"),
        (4, "discussion"),
    ]


def test_downgrade_turns_every_discussion_usage_back_into_chat_usage(
    connection: sa.Connection,
) -> None:
    migration._rename_task_type(connection, "chat", "discussion")
    migration._rename_task_type(connection, "discussion", "chat")

    assert task_types(connection) == [(1, "chat"), (2, "quiz"), (3, "digest"), (4, "chat")]
