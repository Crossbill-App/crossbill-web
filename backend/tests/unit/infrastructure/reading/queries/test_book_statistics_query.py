"""Tests for the book-reading-statistics read model."""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import CharacterOffset
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.services.reading_activity_calculator import ReadingActivityCalculator
from src.domain.reading.services.reading_statistics_calculator import ReadingStatisticsCalculator
from src.infrastructure.reading.queries.book_statistics_query import BookStatisticsQuery
from src.models import Book, User
from tests.conftest import create_test_book, create_test_page_view, create_test_reading_session

DEFAULT_USER_ID = 1

# The reader's today, fixed so the activity window a test asserts on is the
# window it asked for.
TODAY = date(2024, 6, 1)


@pytest.fixture
def query(db_session: AsyncSession) -> BookStatisticsQuery:
    """The query service wired the way the container wires it."""
    return BookStatisticsQuery(
        db=db_session,
        statistics_calculator=ReadingStatisticsCalculator(
            activity_calculator=ReadingActivityCalculator()
        ),
    )


async def set_length(db_session: AsyncSession, book: Book, total_characters: int) -> None:
    """Give the book the length progress is measured against."""
    book.total_characters = CharacterOffset(total_characters)
    await db_session.commit()


async def create_minutes_on_screen(
    db_session: AsyncSession, book: Book, user_id: int, day: int, minutes: int
) -> None:
    """Record a session at 20:00 on ``day`` January 2024 with a page on screen ``minutes``."""
    session = await create_test_reading_session(
        db_session, book, user_id, datetime(2024, 1, day, 20, tzinfo=UTC), minutes=minutes
    )
    await create_test_page_view(db_session, session, 0, 1500, seconds=minutes * 60)


async def test_missing_book_is_distinguished_from_a_book_without_reading_sessions(
    query: BookStatisticsQuery, test_book: Book
) -> None:
    empty = await query.get_statistics(BookId(test_book.id), UserId(DEFAULT_USER_ID), TODAY, UTC)
    assert empty is not None
    assert empty.reading_session_count == 0
    assert empty.total_reading_seconds == 0

    missing = await query.get_statistics(
        BookId(test_book.id + 999), UserId(DEFAULT_USER_ID), TODAY, UTC
    )
    assert missing is None


async def test_another_users_book_is_invisible(
    query: BookStatisticsQuery, test_book: Book, other_user: User
) -> None:
    assert (
        await query.get_statistics(BookId(test_book.id), UserId(other_user.id), TODAY, UTC) is None
    )


async def test_reading_sessions_are_summed_across_the_book(
    query: BookStatisticsQuery, db_session: AsyncSession, test_book: Book
) -> None:
    for day, minutes in [(1, 30), (5, 10)]:
        await create_minutes_on_screen(db_session, test_book, DEFAULT_USER_ID, day, minutes)

    statistics = await query.get_statistics(
        BookId(test_book.id), UserId(DEFAULT_USER_ID), TODAY, UTC
    )

    assert statistics is not None
    assert statistics.reading_session_count == 2
    assert statistics.total_reading_seconds == 40 * 60
    assert statistics.average_reading_session_seconds == 20 * 60
    assert statistics.reading_span_days == 5


async def test_reading_sessions_of_another_book_or_another_user_are_excluded(
    query: BookStatisticsQuery, db_session: AsyncSession, test_book: Book, other_user: User
) -> None:
    other_book = await create_test_book(
        db_session=db_session, user_id=DEFAULT_USER_ID, title="Other Book"
    )
    await create_minutes_on_screen(db_session, test_book, DEFAULT_USER_ID, 1, 30)
    await create_minutes_on_screen(db_session, other_book, DEFAULT_USER_ID, 2, 30)
    await create_minutes_on_screen(db_session, test_book, other_user.id, 3, 30)

    statistics = await query.get_statistics(
        BookId(test_book.id), UserId(DEFAULT_USER_ID), TODAY, UTC
    )

    assert statistics is not None
    assert statistics.reading_session_count == 1
    assert statistics.total_reading_seconds == 30 * 60


async def test_progress_is_measured_from_the_latest_reading_sessions_stop(
    query: BookStatisticsQuery, db_session: AsyncSession, test_book: Book
) -> None:
    await set_length(db_session, test_book, 2000)
    await create_test_reading_session(
        db_session,
        test_book,
        DEFAULT_USER_ID,
        datetime(2024, 1, 1, 20, tzinfo=UTC),
        stop_offset=200,
    )
    await create_test_reading_session(
        db_session,
        test_book,
        DEFAULT_USER_ID,
        datetime(2024, 1, 2, 20, tzinfo=UTC),
        stop_offset=1500,
    )

    statistics = await query.get_statistics(
        BookId(test_book.id), UserId(DEFAULT_USER_ID), TODAY, UTC
    )

    assert statistics is not None
    assert statistics.progress_percent == 75
