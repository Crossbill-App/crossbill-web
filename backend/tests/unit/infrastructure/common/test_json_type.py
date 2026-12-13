"""Every JSON column stores Python None as SQL NULL, and is jsonb on Postgres."""

import pytest
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.types import JSON

from src.database import Base
from src.models import AIChatSession, Chapter, User


def test_every_json_column_stores_none_as_sql_null() -> None:
    json_types = {
        f"{column} ({dialect.name})": json_type
        for table in Base.metadata.tables.values()
        for column in table.columns
        for dialect in (sqlite.dialect(), postgresql.dialect())
        if isinstance(json_type := column.type.dialect_impl(dialect), JSON)
    }

    assert "ai_chat_sessions.message_history (postgresql)" in json_types
    assert [name for name, json_type in json_types.items() if not json_type.none_as_null] == []


def test_every_json_column_is_jsonb_on_postgres() -> None:
    json_types = {
        str(column): json_type
        for table in Base.metadata.tables.values()
        for column in table.columns
        if isinstance(json_type := column.type.dialect_impl(postgresql.dialect()), JSON)
    }

    assert "ai_chat_sessions.message_history" in json_types
    assert [
        name for name, json_type in json_types.items() if not isinstance(json_type, JSONB)
    ] == []


async def test_none_in_a_required_json_column_is_rejected(
    db_session: AsyncSession, test_user: User, test_chapter: Chapter
) -> None:
    db_session.add(
        AIChatSession(
            user_id=test_user.id,
            chapter_id=test_chapter.id,
            session_type="discussion",
            message_history=None,
        )
    )

    with pytest.raises(IntegrityError):
        await db_session.flush()
