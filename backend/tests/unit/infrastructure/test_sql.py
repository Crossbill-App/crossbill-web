import pytest
from sqlalchemy.dialects import postgresql, sqlite
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from src.infrastructure.common.sql import dialect_insert, escape_like_pattern
from src.infrastructure.reading.orm.associations import highlight_tags


def test_escape_like_pattern_escapes_percent() -> None:
    assert escape_like_pattern("50%") == "50\\%"


def test_escape_like_pattern_escapes_underscore() -> None:
    assert escape_like_pattern("foo_bar") == "foo\\_bar"


def test_escape_like_pattern_escapes_backslash_first() -> None:
    # Backslash must be escaped before % / _ so we don't double-escape our
    # own escape character.
    assert escape_like_pattern("a\\%b") == "a\\\\\\%b"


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
    """The API tests run on SQLite, so they never take the Postgres branch."""
    engine = create_async_engine(url)
    try:
        async with AsyncSession(engine) as db:
            statement = dialect_insert(db, highlight_tags)
    finally:
        await engine.dispose()

    assert isinstance(statement, dialect_insert_class)
