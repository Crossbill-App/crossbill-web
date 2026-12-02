"""Migration 089 drops the Position columns only once every Character Offset is counted."""

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.models import Book, User
from tests.conftest import create_test_book
from tests.migrations import load_migration

migration = load_migration("089_drop_position_columns.py")


async def check_offsets_counted(db_session: AsyncSession) -> None:
    await db_session.run_sync(
        lambda session: migration._require_counted_offsets(session.connection())
    )


async def epub_book(db_session: AsyncSession, user: User, offsets_version: int | None) -> Book:
    book = await create_test_book(db_session, user.id, "Counted?", ebook_file="book.epub")
    book.offsets_version = offsets_version
    await db_session.commit()
    return book


async def test_a_book_whose_epub_no_rule_has_counted_stops_the_migration(
    db_session: AsyncSession, test_user: User
) -> None:
    await epub_book(db_session, test_user, offsets_version=1)
    uncounted = await epub_book(db_session, test_user, offsets_version=None)

    with pytest.raises(RuntimeError, match=rf"book ids {uncounted.id}\. Deploy release v0\.36\.0"):
        await check_offsets_counted(db_session)


async def test_a_library_counted_by_any_rule_lets_the_migration_run(
    db_session: AsyncSession, test_user: User
) -> None:
    await epub_book(db_session, test_user, offsets_version=1)
    await epub_book(db_session, test_user, offsets_version=2)
    await create_test_book(db_session, test_user.id, "No EPUB yet")

    await check_offsets_counted(db_session)
