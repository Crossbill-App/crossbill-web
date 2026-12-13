"""The suite runs on SQLite, so only here does an upsert meet the Postgres dialect."""

import pytest
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from src.infrastructure.common.sql import dialect_insert
from src.infrastructure.reading.orm.associations import highlight_tags


@pytest.mark.parametrize(
    ("url", "dialect_insert_class"),
    [
        ("postgresql+psycopg://user@localhost/db", postgresql.Insert),
        ("sqlite+aiosqlite://", sqlite.Insert),
    ],
)
async def test_an_insert_speaks_the_sessions_dialect(
    url: str, dialect_insert_class: type[postgresql.Insert | sqlite.Insert]
) -> None:
    engine = create_async_engine(url)
    try:
        statement = dialect_insert(AsyncSession(engine), highlight_tags)
    finally:
        await engine.dispose()

    assert isinstance(statement, dialect_insert_class)
