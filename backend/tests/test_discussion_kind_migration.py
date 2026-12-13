"""Migration 122 stores the open flow of an AI Chat Session as "discussion", not "chat".

The rename runs on its own, since SQLite cannot add the check constraint that follows it.
"""

from collections.abc import Iterator

import pytest
import sqlalchemy as sa

from tests.migrations import connection_to, load_migration

migration = load_migration("122_ai_chat_session_discussion_kind.py")

ai_chat_sessions = sa.Table(
    "ai_chat_sessions",
    sa.MetaData(),
    sa.Column("id", sa.Integer, primary_key=True),
    sa.Column("session_type", sa.String(50), nullable=False),
)


@pytest.fixture
def connection() -> Iterator[sa.Connection]:
    with connection_to(ai_chat_sessions) as connection:
        connection.execute(
            ai_chat_sessions.insert(),
            [
                {"id": 1, "session_type": "chat"},
                {"id": 2, "session_type": "quiz"},
                {"id": 3, "session_type": "chat"},
            ],
        )
        yield connection


def kinds(connection: sa.Connection) -> list[tuple[int, str]]:
    rows = connection.execute(
        sa.select(ai_chat_sessions.c.id, ai_chat_sessions.c.session_type).order_by(
            ai_chat_sessions.c.id
        )
    )
    return [tuple(row) for row in rows]


def test_upgrade_turns_every_chat_into_a_discussion_and_leaves_quizzes(
    connection: sa.Connection,
) -> None:
    migration._rename_kind(connection, "chat", "discussion")

    assert kinds(connection) == [(1, "discussion"), (2, "quiz"), (3, "discussion")]


def test_downgrade_turns_every_discussion_back_into_a_chat(connection: sa.Connection) -> None:
    migration._rename_kind(connection, "chat", "discussion")
    migration._rename_kind(connection, "discussion", "chat")

    assert kinds(connection) == [(1, "chat"), (2, "quiz"), (3, "chat")]
