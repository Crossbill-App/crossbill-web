"""Tests for the book reading-statistics API endpoint."""

from datetime import UTC, date, datetime
from typing import Any

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.domain.common.value_objects import CharacterOffset
from src.models import Book, User
from tests.conftest import (
    create_paged_reading_session,
    create_test_book,
    create_test_page_view,
    create_test_reading_session,
    readers_today,
)

DEFAULT_USER_ID = 1
OTHER_USER_ID = 2


async def add_three_days_of_paged_reading(db_session: AsyncSession, book: Book) -> None:
    """10, 30 and 60 pages on consecutive days -- a median of 30, so cuts at 15 and 45."""
    for day, pages in enumerate([10, 30, 60], start=1):
        await create_paged_reading_session(
            db_session, book, DEFAULT_USER_ID, datetime(2024, 3, day, 20, tzinfo=UTC), pages
        )


THREE_DAYS_OF_PAGES = [
    {"date": "2024-03-01", "pages": 10, "level": 1},
    {"date": "2024-03-02", "pages": 30, "level": 2},
    {"date": "2024-03-03", "pages": 60, "level": 4},
]
"""The grid ``add_three_days_of_paged_reading`` draws."""


async def get_statistics(
    client: AsyncClient, book_id: int, params: dict[str, str] | None = None
) -> dict[str, Any]:
    """Read a book's statistics, asserting the request succeeded."""
    response = await client.get(f"/api/v1/books/{book_id}/statistics", params=params)
    assert response.status_code == status.HTTP_200_OK
    return response.json()


async def assert_not_found(client: AsyncClient, book_id: int) -> None:
    """Read a book's statistics, asserting the app's stable 404 answered instead.

    The payload matters as much as the status: it is what the client branches
    on, and it must name no book the caller cannot see.
    """
    response = await client.get(f"/api/v1/books/{book_id}/statistics")

    assert response.status_code == status.HTTP_404_NOT_FOUND
    assert response.json() == {
        "error": "not_found",
        "message": "The requested resource was not found.",
    }


async def add_sessions_either_side_of_utc_midnight(db_session: AsyncSession, book: Book) -> None:
    """Two 20-page sessions at 00:15 and 07:00 on 16 March in Helsinki -- 15 and 16 March in UTC."""
    for start in [datetime(2024, 3, 15, 22, 15, tzinfo=UTC), datetime(2024, 3, 16, 5, tzinfo=UTC)]:
        await create_paged_reading_session(db_session, book, DEFAULT_USER_ID, start, 20)


class TestGetBookStatistics:
    """GET /api/v1/books/{book_id}/statistics."""

    async def test_totals_every_reading_session_of_the_book(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        test_book.total_characters = CharacterOffset(4000)
        await db_session.commit()
        first = await create_test_reading_session(
            db_session, test_book, DEFAULT_USER_ID, datetime(2024, 3, 1, 20, tzinfo=UTC), minutes=30
        )
        await create_test_page_view(db_session, first, 0, 1500, seconds=30 * 60)
        second = await create_test_reading_session(
            db_session,
            test_book,
            DEFAULT_USER_ID,
            datetime(2024, 3, 4, 20, tzinfo=UTC),
            minutes=50,
            stop_offset=3000,
        )
        await create_test_page_view(db_session, second, 1500, 3000, seconds=50 * 60)

        body = await get_statistics(client, test_book.id)

        assert body["reading_session_count"] == 2
        assert body["total_reading_seconds"] == 80 * 60
        assert body["average_reading_session_seconds"] == 40 * 60
        assert body["first_reading_session_start"].startswith("2024-03-01T20:00:00")
        assert body["last_reading_session_end"].startswith("2024-03-04T20:50:00")
        assert body["reading_span_days"] == 4
        assert body["progress_percent"] == 75

    async def test_reading_time_is_the_page_views_time_on_screen_not_the_reading_sessions_span(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        """The flicked-past page counts too: it was on screen, only too briefly to read."""
        first = await create_test_reading_session(
            db_session, test_book, DEFAULT_USER_ID, datetime(2024, 3, 1, 20, tzinfo=UTC), minutes=60
        )
        await create_test_page_view(db_session, first, 0, 3000, seconds=10 * 60)
        await create_test_page_view(db_session, first, 3000, 6000, seconds=5)
        second = await create_test_reading_session(
            db_session, test_book, DEFAULT_USER_ID, datetime(2024, 3, 2, 20, tzinfo=UTC), minutes=60
        )
        await create_test_page_view(db_session, second, 6000, 7500, seconds=95)

        body = await get_statistics(client, test_book.id)

        assert body["total_reading_seconds"] == 10 * 60 + 5 + 95
        assert body["average_reading_session_seconds"] == 350

    async def test_a_book_nobody_has_opened_reports_nothing_rather_than_failing(
        self, client: AsyncClient, test_book: Book
    ) -> None:
        body = await get_statistics(client, test_book.id)

        assert body["reading_session_count"] == 0
        assert body["total_reading_seconds"] == 0
        assert body["average_reading_session_seconds"] is None
        assert body["first_reading_session_start"] is None
        assert body["last_reading_session_end"] is None
        assert body["reading_span_days"] is None
        assert body["progress_percent"] is None

    async def test_another_users_book_is_not_found(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        db_session.add(User(id=OTHER_USER_ID, email="other@test.com"))
        await db_session.commit()
        their_book = await create_test_book(
            db_session=db_session, user_id=OTHER_USER_ID, title="Their Book"
        )
        await create_test_reading_session(
            db_session, their_book, OTHER_USER_ID, datetime(2024, 3, 1, 20, tzinfo=UTC)
        )

        await assert_not_found(client, their_book.id)

    async def test_a_missing_book_is_not_found(self, client: AsyncClient, test_book: Book) -> None:
        await assert_not_found(client, test_book.id + 999)

    async def test_the_span_is_counted_in_the_requested_timezone(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        await add_sessions_either_side_of_utc_midnight(db_session, test_book)

        assert (await get_statistics(client, test_book.id))["reading_span_days"] == 2
        helsinki = await get_statistics(client, test_book.id, {"tz": "Europe/Helsinki"})
        assert helsinki["reading_span_days"] == 1

    async def test_an_unknown_timezone_falls_back_to_utc_rather_than_failing(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        await add_sessions_either_side_of_utc_midnight(db_session, test_book)

        body = await get_statistics(client, test_book.id, {"tz": "Mars/Olympus_Mons"})

        assert body["reading_span_days"] == 2

    async def test_a_timezone_no_filesystem_could_hold_falls_back_to_utc_too(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        """A name too long to be a path fails the lookup differently, and must not 500."""
        await add_sessions_either_side_of_utc_midnight(db_session, test_book)

        body = await get_statistics(client, test_book.id, {"tz": "a" * 10_000})

        assert body["reading_span_days"] == 2


class TestBookActivityGrid:
    """The daily activity grid carried by GET /api/v1/books/{book_id}/statistics."""

    async def test_days_are_coloured_against_this_books_typical_day(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        await add_three_days_of_paged_reading(db_session, test_book)

        activity = (await get_statistics(client, test_book.id))["activity"]

        assert activity["days"] == THREE_DAYS_OF_PAGES

    async def test_the_grid_spans_a_year_ending_on_the_last_day_read(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        """This book was last read long before today, so today would be a year of nothing."""
        await add_three_days_of_paged_reading(db_session, test_book)

        activity = (await get_statistics(client, test_book.id))["activity"]

        assert activity["window_end"] == "2024-03-03"
        assert activity["window_start"] == "2023-03-05"

    async def test_the_grid_ends_on_the_readers_today_for_a_book_still_being_read(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        """So the fortnight since the last session shows as the gap it is."""
        await add_three_days_of_paged_reading(db_session, test_book)

        with readers_today(date(2024, 3, 17)):
            activity = (await get_statistics(client, test_book.id))["activity"]

        assert activity["window_end"] == "2024-03-17"
        assert activity["window_start"] == "2023-03-19"
        assert [day["date"] for day in activity["days"]] == [
            "2024-03-01",
            "2024-03-02",
            "2024-03-03",
        ]

    async def test_pages_paged_back_over_in_one_reading_session_count_once(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        session = await create_test_reading_session(
            db_session, test_book, DEFAULT_USER_ID, datetime(2024, 3, 1, 20, tzinfo=UTC)
        )
        for start, end in [(0, 15_000), (7_500, 15_000), (15_000, 30_000)]:
            await create_test_page_view(db_session, session, start, end)

        activity = (await get_statistics(client, test_book.id))["activity"]

        assert activity["days"] == [{"date": "2024-03-01", "pages": 20, "level": 2}]

    async def test_a_day_that_only_flicked_past_a_page_gets_the_lightest_square(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        await add_three_days_of_paged_reading(db_session, test_book)
        flicked = await create_test_reading_session(
            db_session, test_book, DEFAULT_USER_ID, datetime(2024, 3, 4, 20, tzinfo=UTC)
        )
        await create_test_page_view(db_session, flicked, 150_000, 151_500, seconds=1)

        activity = (await get_statistics(client, test_book.id))["activity"]

        assert activity["days"] == [
            *THREE_DAYS_OF_PAGES,
            {"date": "2024-03-04", "pages": 0, "level": 1},
        ]

    async def test_days_are_bucketed_in_the_requested_timezone(
        self, client: AsyncClient, db_session: AsyncSession, test_book: Book
    ) -> None:
        await add_sessions_either_side_of_utc_midnight(db_session, test_book)

        in_utc = (await get_statistics(client, test_book.id))["activity"]
        in_helsinki = (await get_statistics(client, test_book.id, {"tz": "Europe/Helsinki"}))[
            "activity"
        ]

        assert [day["date"] for day in in_utc["days"]] == ["2024-03-15", "2024-03-16"]
        assert in_helsinki["days"] == [{"date": "2024-03-16", "pages": 40, "level": 2}]

    async def test_a_book_nobody_has_opened_has_no_grid(
        self, client: AsyncClient, test_book: Book
    ) -> None:
        assert (await get_statistics(client, test_book.id))["activity"] is None
