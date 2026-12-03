"""Migration 092 stores every highlight under the chapter its start offset falls in."""

from datetime import UTC, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import CharacterOffset, CharacterRange
from src.models import Book, Chapter, Highlight, User
from tests.conftest import create_test_book, create_test_chapter, create_test_highlight
from tests.migrations import load_migration

migration = load_migration("092_attribute_highlights_by_offset.py")

FIRST_HALF = CharacterRange(CharacterOffset(100), CharacterOffset(200))
SECOND_HALF = CharacterRange(CharacterOffset(200), CharacterOffset(300))
IN_SECOND_HALF = CharacterRange(CharacterOffset(200), CharacterOffset(210))
BEFORE_THE_FIRST_CHAPTER = CharacterRange(CharacterOffset(0), CharacterOffset(10))


async def chapter_after_migrating(db_session: AsyncSession, highlight: Highlight) -> int | None:
    await db_session.run_sync(lambda session: migration._attribute_by_offset(session.connection()))
    await db_session.refresh(highlight)
    return highlight.chapter_id


@pytest.fixture
async def book(db_session: AsyncSession, test_user: User) -> Book:
    """A book whose offsets a rule has counted."""
    counted = await create_test_book(db_session, test_user.id, "Chaptered")
    counted.offsets_version = 1
    await db_session.commit()
    return counted


@pytest.fixture
async def first(db_session: AsyncSession, book: Book) -> Chapter:
    return await create_test_chapter(db_session, book, "Exercises", 1, offsets=FIRST_HALF)


@pytest.fixture
async def second(db_session: AsyncSession, book: Book) -> Chapter:
    return await create_test_chapter(db_session, book, "Exercises", 2, offsets=SECOND_HALF)


async def highlight(
    db_session: AsyncSession,
    book: Book,
    offsets: CharacterRange,
    chapter: Chapter | None,
    deleted_at: datetime | None = None,
) -> Highlight:
    return await create_test_highlight(
        db_session,
        book,
        book.user_id,
        text="Marked",
        datetime_str="2024-01-15 14:30:22",
        deleted_at=deleted_at,
        chapter_id=chapter.id if chapter else None,
        offsets=offsets,
    )


async def test_a_highlight_stored_under_another_chapter_is_moved_to_the_one_holding_it(
    db_session: AsyncSession, book: Book, first: Chapter, second: Chapter
) -> None:
    misplaced = await highlight(db_session, book, IN_SECOND_HALF, first)

    assert await chapter_after_migrating(db_session, misplaced) == second.id


async def test_a_highlight_stored_under_no_chapter_gets_the_one_holding_it(
    db_session: AsyncSession, book: Book, first: Chapter, second: Chapter
) -> None:
    unattributed = await highlight(db_session, book, IN_SECOND_HALF, None)

    assert await chapter_after_migrating(db_session, unattributed) == second.id


async def test_a_highlight_no_chapter_holds_is_left_under_none(
    db_session: AsyncSession, book: Book, first: Chapter
) -> None:
    in_the_front_matter = await highlight(db_session, book, BEFORE_THE_FIRST_CHAPTER, first)

    assert await chapter_after_migrating(db_session, in_the_front_matter) is None


async def test_a_counted_book_none_of_whose_chapters_has_a_range_attributes_nothing(
    db_session: AsyncSession, book: Book
) -> None:
    unplaced = await create_test_chapter(db_session, book, "Unplaced", 1)
    attributed_by_number = await highlight(db_session, book, IN_SECOND_HALF, unplaced)

    assert await chapter_after_migrating(db_session, attributed_by_number) is None


async def test_a_book_whose_offsets_no_rule_has_counted_keeps_its_attribution(
    db_session: AsyncSession, book: Book
) -> None:
    book.offsets_version = None
    unplaced = await create_test_chapter(db_session, book, "Unplaced", 1)
    attributed_by_number = await highlight(db_session, book, IN_SECOND_HALF, unplaced)

    assert await chapter_after_migrating(db_session, attributed_by_number) == unplaced.id


async def test_a_deleted_highlight_is_moved_too(
    db_session: AsyncSession, book: Book, first: Chapter, second: Chapter
) -> None:
    deleted = await highlight(
        db_session, book, IN_SECOND_HALF, first, deleted_at=datetime(2026, 2, 1, tzinfo=UTC)
    )

    assert await chapter_after_migrating(db_session, deleted) == second.id


async def test_another_books_chapter_holding_the_same_offsets_is_not_used(
    db_session: AsyncSession, test_user: User, book: Book, first: Chapter
) -> None:
    another_book = await create_test_book(db_session, test_user.id, "Another")
    await create_test_chapter(db_session, another_book, "Elsewhere", 1, offsets=SECOND_HALF)
    held_by_no_chapter_of_its_book = await highlight(db_session, book, IN_SECOND_HALF, first)

    assert await chapter_after_migrating(db_session, held_by_no_chapter_of_its_book) is None
