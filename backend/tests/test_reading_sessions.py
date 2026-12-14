"""Tests for reading sessions API endpoints."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any, NamedTuple

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status
from structlog.testing import capture_logs

from src import models
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.value_objects import CharacterOffset, CharacterRange
from tests.conftest import (
    MINIMUM_READING_TIME_SECONDS,
    attach_minimal_epub,
    create_test_book,
    create_test_highlight,
    create_test_page_view,
    create_test_reading_session,
)
from tests.test_locator_ingest import (
    CH1_P1,
    CH1_P4,
    CH1_P4_END,
    CH2_P1_END,
    PLACEABLE_END,
    PLACEABLE_START,
    UNPLACEABLE_END,
    UNPLACEABLE_START,
    page_view,
)

# Default user ID used by services (matches conftest default user)
DEFAULT_USER_ID = 1


# --- NamedTuples for composite fixtures ---


class BookWithSessions(NamedTuple):
    book: models.Book
    sessions: list[models.ReadingSession]


# --- Fixtures for common test data ---


@pytest.fixture
async def test_book(db_session: AsyncSession, storage_dir: Path) -> models.Book:
    """Create a test book with default values."""
    book = await create_test_book(
        db_session=db_session,
        user_id=DEFAULT_USER_ID,
        title="Test Book",
        author="Test Author",
        ereader_book_id="test-client-book-id",
    )
    return await attach_minimal_epub(db_session, book, storage_dir)


@pytest.fixture
async def test_reading_session(
    db_session: AsyncSession, test_book: models.Book
) -> models.ReadingSession:
    """Create a test reading session for the test book."""
    return await hour_of_reading(db_session, test_book, day=15, device_id="test-device-1")


@pytest.fixture
async def book_with_sessions(db_session: AsyncSession, test_book: models.Book) -> BookWithSessions:
    """Create a test book with multiple reading sessions."""
    session1 = await hour_of_reading(db_session, test_book, day=15, device_id="device-1")
    session2 = await hour_of_reading(db_session, test_book, day=16, device_id="device-1")
    return BookWithSessions(book=test_book, sessions=[session1, session2])


async def hour_of_reading(
    db_session: AsyncSession, book: models.Book, day: int, device_id: str
) -> models.ReadingSession:
    """A session from 10:00 to 11:00 UTC on the given day of January 2024."""
    return await create_test_reading_session(
        db_session,
        book,
        DEFAULT_USER_ID,
        datetime(2024, 1, day, 10, tzinfo=UTC),
        minutes=60,
        device_id=device_id,
    )


# Chapter one's first paragraph to its third; a session of it alone stops at offset 11.
PAGE_VIEW = page_view(CH1_P1, PLACEABLE_END)


def pushed_session(start_time: str, end_time: str, **fields: object) -> dict[str, object]:
    """One session as the plugin sends it, showing ``PAGE_VIEW`` on ``kobo-1`` unless told
    otherwise."""
    return {
        "start_time": start_time,
        "end_time": end_time,
        "device_id": "kobo-1",
        "page_views": [PAGE_VIEW],
        **fields,
    }


async def push_sessions(plugin_client: AsyncClient, *sessions: dict[str, object]) -> Response:
    return await plugin_client.post(
        "/api/v1/reading_sessions/sync",
        json={"client_book_id": "test-client-book-id", "sessions": list(sessions)},
    )


async def stored_sessions(db_session: AsyncSession) -> list[models.ReadingSession]:
    result = await db_session.execute(
        select(models.ReadingSession).order_by(models.ReadingSession.start_time)
    )
    return list(result.scalars().all())


class TestPushReadingSessions:
    """Test suite for POST /reading_sessions/sync endpoint."""

    async def test_a_reading_session_is_stored_as_where_it_stopped_and_its_range_and_pages_are_ignored(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        """Plugins up to 0.17 send a range and pages, which the schema drops."""
        response = await push_sessions(
            plugin_client,
            pushed_session(
                "2024-01-15T10:00:00Z",
                "2024-01-15T11:00:00Z",
                device_id="kindle-123",
                start_xpoint=CH1_P1,
                end_xpoint=CH1_P4,
                start_page=10,
                end_page=50,
            ),
        )

        assert response.status_code == status.HTTP_200_OK, response.text
        assert response.json() == {
            "message": "Created 1 session.",
            "book_id": test_book.id,
            "created_count": 1,
            "skipped_duplicate_count": 0,
            "refused_count": 0,
        }
        [session] = await stored_sessions(db_session)
        assert session.book_id == test_book.id
        assert session.device_id == "kindle-123"
        assert session.start_time.replace(tzinfo=UTC) == datetime(2024, 1, 15, 10, tzinfo=UTC)
        assert session.end_time.replace(tzinfo=UTC) == datetime(2024, 1, 15, 11, tzinfo=UTC)
        assert (session.stop_xpoint, session.stop_offset) == (CH1_P1, CharacterOffset(11))

    async def test_a_reading_session_whose_page_views_run_backward_is_stored_with_all_of_them(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        """Where it stopped is its last Page View, behind every other one."""
        response = await push_sessions(
            plugin_client,
            pushed_session(
                "2024-01-15T10:00:00Z",
                "2024-01-15T11:00:00Z",
                page_views=[
                    page_view(CH1_P4, CH1_P4_END, shown_at="10:05:00"),
                    page_view(PLACEABLE_START, PLACEABLE_END, shown_at="10:20:00"),
                    page_view(CH1_P1, PLACEABLE_START, shown_at="10:40:00"),
                ],
            ),
        )

        assert response.status_code == status.HTTP_200_OK, response.text
        assert response.json()["created_count"] == 1
        [session] = await stored_sessions(db_session)
        assert (session.stop_xpoint, session.stop_offset) == (CH1_P1, CharacterOffset(11))
        page_view_starts = await db_session.scalars(
            select(models.PageView.start_offset)
            .filter_by(reading_session_id=session.id)
            .order_by(models.PageView.shown_at)
        )
        assert list(page_view_starts) == [CharacterOffset(n) for n in (136, 103, 11)]

    async def test_reading_sessions_that_cannot_be_kept_are_refused_counted_and_answered_with_200(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        """Every refusal is permanent, so the plugin is right to mark them sent."""
        with capture_logs() as logs:
            response = await push_sessions(
                plugin_client,
                pushed_session("2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", device_id="kept"),
                pushed_session(
                    "2024-01-16T11:00:00Z", "2024-01-16T10:00:00Z", device_id="ends-first"
                ),
                pushed_session(
                    "2024-01-17T10:00:00Z",
                    "2024-01-17T11:00:00Z",
                    device_id="too-short",
                    page_views=[
                        page_view(
                            CH1_P1, PLACEABLE_END, duration_seconds=MINIMUM_READING_TIME_SECONDS - 1
                        )
                    ],
                ),
                pushed_session(
                    "2024-01-18T10:00:00Z",
                    "2024-01-18T11:00:00Z",
                    device_id="off-the-book",
                    page_views=[page_view(UNPLACEABLE_START, UNPLACEABLE_END)],
                ),
            )

        assert response.status_code == status.HTTP_200_OK, response.text
        assert response.json() == {
            "message": "Created 1 session. 3 refused.",
            "book_id": test_book.id,
            "created_count": 1,
            "skipped_duplicate_count": 0,
            "refused_count": 3,
        }
        assert [
            (entry["device_id"], entry["reason"])
            for entry in logs
            if entry["event"] == "refusing_reading_session"
        ] == [
            ("ends-first", "end_before_start"),
            ("too-short", "too_short"),
            ("off-the-book", "no_page_view"),
        ]
        assert [session.device_id for session in await stored_sessions(db_session)] == ["kept"]

    async def test_push_naive_timestamps_as_utc(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        response = await push_sessions(
            plugin_client, pushed_session("2024-01-15T10:00:00", "2024-01-15T11:00:00")
        )

        assert response.status_code == status.HTTP_200_OK
        [session] = await stored_sessions(db_session)
        assert session.start_time.replace(tzinfo=UTC) == datetime(2024, 1, 15, 10, tzinfo=UTC)
        assert session.end_time.replace(tzinfo=UTC) == datetime(2024, 1, 15, 11, tzinfo=UTC)

    async def test_push_offset_timestamps_normalized_to_utc(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        response = await push_sessions(
            plugin_client, pushed_session("2024-01-15T10:00:00+02:00", "2024-01-15T11:00:00+02:00")
        )

        assert response.status_code == status.HTTP_200_OK
        [session] = await stored_sessions(db_session)
        assert session.start_time.replace(tzinfo=UTC) == datetime(2024, 1, 15, 8, tzinfo=UTC)
        assert session.end_time.replace(tzinfo=UTC) == datetime(2024, 1, 15, 9, tzinfo=UTC)

    async def test_push_bulk_reading_sessions_success(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        response = await push_sessions(
            plugin_client,
            pushed_session("2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", device_id="device-1"),
            pushed_session("2024-01-16T10:00:00Z", "2024-01-16T11:00:00Z", device_id="device-1"),
            pushed_session("2024-01-17T10:00:00Z", "2024-01-17T11:00:00Z", device_id="device-1"),
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["created_count"] == 3
        assert [
            session.start_time.replace(tzinfo=UTC).day
            for session in await stored_sessions(db_session)
        ] == [15, 16, 17]

    async def test_a_duplicate_reading_session_is_stored_once(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        session = pushed_session(
            "2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", device_id="kindle-123"
        )

        first = await push_sessions(plugin_client, session)
        second = await push_sessions(plugin_client, session)

        assert (first.json()["created_count"], first.json()["skipped_duplicate_count"]) == (1, 0)
        assert (second.json()["created_count"], second.json()["skipped_duplicate_count"]) == (0, 1)
        assert len(await stored_sessions(db_session)) == 1

    async def test_push_same_time_different_device_allowed(
        self, plugin_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        response = await push_sessions(
            plugin_client,
            pushed_session("2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", device_id="device-1"),
            pushed_session("2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", device_id="device-2"),
        )

        assert response.status_code == status.HTTP_200_OK
        assert {s.device_id for s in await stored_sessions(db_session)} == {"device-1", "device-2"}

    @pytest.mark.parametrize(
        "sessions",
        [
            [{"end_time": "2024-01-15T11:00:00Z", "page_views": [PAGE_VIEW]}],
            [{"start_time": "2024-01-15T10:00:00Z", "end_time": "2024-01-15T11:00:00Z"}],
            [pushed_session("2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", page_views=[])],
            [pushed_session("invalid-date", "2024-01-15T11:00:00Z")],
            [
                {
                    key: value
                    for key, value in pushed_session(
                        "2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z"
                    ).items()
                    if key != "device_id"
                }
            ],
            [pushed_session("2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", device_id="")],
            [
                pushed_session(
                    "2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", device_id=WEB_READER_DEVICE_ID
                )
            ],
            [
                pushed_session("2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z"),
                {"start_time": "2024-01-16T10:00:00Z", "end_time": "2024-01-16T11:00:00Z"},
            ],
        ],
        ids=[
            "missing_required_field",
            "missing_page_views",
            "empty_page_views",
            "invalid_datetime",
            "missing_device_id",
            "empty_device_id",
            "web_reader_device_id",
            "mixed_valid_invalid",
        ],
    )
    async def test_push_invalid_reading_sessions_returns_422(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        sessions: list[dict[str, object]],
    ) -> None:
        """Test that invalid session payloads return 422 and nothing is saved."""
        response = await push_sessions(plugin_client, *sessions)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert await stored_sessions(db_session) == []


class TestGetBookReadingSessions:
    """Test suite for GET /books/:id/reading_sessions endpoint."""

    async def test_get_reading_sessions_success(
        self, client: AsyncClient, book_with_sessions: BookWithSessions
    ) -> None:
        """Test successful retrieval of reading sessions for a book."""
        book, sessions = book_with_sessions

        response = await client.get(f"/api/v1/books/{book.id}/reading_sessions")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "items" in data
        assert len(data["items"]) == 2
        assert data["total"] == 2

        # Verify session data matches database records
        returned_ids = {s["id"] for s in data["items"]}
        expected_ids = {s.id for s in sessions}
        assert returned_ids == expected_ids

    async def test_get_reading_sessions_ordered_by_start_time_desc(
        self, client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        """Test that sessions are ordered by start_time descending (newest first)."""
        older_session = await hour_of_reading(
            db_session, test_book, day=15, device_id="device-older"
        )
        newer_session = await hour_of_reading(
            db_session, test_book, day=17, device_id="device-newer"
        )

        response = await client.get(f"/api/v1/books/{test_book.id}/reading_sessions")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        sessions = data["items"]

        # Newer session should come first
        assert sessions[0]["id"] == newer_session.id
        assert sessions[0]["device_id"] == "device-newer"
        assert sessions[1]["id"] == older_session.id
        assert sessions[1]["device_id"] == "device-older"

    async def test_a_reading_session_shows_the_pages_it_read_once_each(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_reading_session: models.ReadingSession,
    ) -> None:
        """Paging back gives one range, a jump to the notes a second: 105-107 and 141."""
        for start, end in [
            (157_500, 159_000),
            (156_000, 157_500),
            (157_500, 159_000),
            (159_000, 160_500),
            (210_000, 211_500),
        ]:
            await create_test_page_view(db_session, test_reading_session, start, end)

        response = await client.get(
            f"/api/v1/books/{test_reading_session.book_id}/reading_sessions"
        )

        assert response.status_code == status.HTTP_200_OK
        (session,) = response.json()["items"]
        assert session["pages_read"] == 4
        assert session["standard_page_ranges"] == [
            {"first": 105, "last": 107},
            {"first": 141, "last": 141},
        ]
        assert "start_page" not in session
        assert "end_page" not in session

    async def test_a_reading_session_whose_only_page_was_shown_too_briefly_read_no_pages(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_reading_session: models.ReadingSession,
    ) -> None:
        await create_test_page_view(db_session, test_reading_session, 0, 1500, seconds=2)

        response = await client.get(
            f"/api/v1/books/{test_reading_session.book_id}/reading_sessions"
        )

        (session,) = response.json()["items"]
        assert session["pages_read"] == 0
        assert session["standard_page_ranges"] == []

    async def test_a_reading_session_carries_its_page_views_time_on_screen_not_its_span(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_reading_session: models.ReadingSession,
    ) -> None:
        await create_test_page_view(db_session, test_reading_session, 0, 3000, seconds=10 * 60)
        await create_test_page_view(db_session, test_reading_session, 3000, 6000, seconds=2.4)

        response = await client.get(
            f"/api/v1/books/{test_reading_session.book_id}/reading_sessions"
        )

        (session,) = response.json()["items"]
        assert session["reading_seconds"] == 10 * 60 + 2
        assert session["start_time"].startswith("2024-01-15T10:00:00")
        assert session["end_time"].startswith("2024-01-15T11:00:00")

    async def test_each_reading_session_counts_only_its_own_page_views(
        self, client: AsyncClient, db_session: AsyncSession, book_with_sessions: BookWithSessions
    ) -> None:
        book, (first, second) = book_with_sessions
        await create_test_page_view(db_session, first, 0, 3000)
        await create_test_page_view(db_session, second, 3000, 12_000)

        response = await client.get(f"/api/v1/books/{book.id}/reading_sessions")

        pages = {item["id"]: item["pages_read"] for item in response.json()["items"]}
        assert pages == {first.id: 2, second.id: 6}

    async def test_get_reading_sessions_empty(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        """Test getting sessions when book has none."""
        response = await client.get(f"/api/v1/books/{test_book.id}/reading_sessions")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["items"] == []
        assert data["total"] == 0

    async def test_get_reading_sessions_book_not_found(self, client: AsyncClient) -> None:
        """Test getting sessions for non-existent book."""
        response = await client.get("/api/v1/books/99999/reading_sessions")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_get_reading_sessions_pagination(
        self, client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        """Test pagination of reading sessions."""
        for i in range(5):
            await hour_of_reading(db_session, test_book, day=15 + i, device_id=f"device-{i}")

        # Get first 2
        response = await client.get(
            f"/api/v1/books/{test_book.id}/reading_sessions?limit=2&offset=0"
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert len(data["items"]) == 2
        assert data["total"] == 5

        # Get next 2
        response = await client.get(
            f"/api/v1/books/{test_book.id}/reading_sessions?limit=2&offset=2"
        )
        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert len(data["items"]) == 2


class TestReadingSessionCascadeDelete:
    """Test suite for cascade deletion of reading sessions."""

    async def test_reading_sessions_deleted_when_book_deleted(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_reading_session: models.ReadingSession,
    ) -> None:
        """Test that reading sessions are deleted when book is deleted."""
        session_id = test_reading_session.id

        response = await client.delete(f"/api/v1/books/{test_book.id}")
        assert response.status_code == status.HTTP_204_NO_CONTENT

        # Verify session was cascade deleted
        result = await db_session.execute(select(models.ReadingSession).filter_by(id=session_id))
        deleted_session = result.scalar_one_or_none()
        assert deleted_session is None


async def highlights_starting_at(db_session: AsyncSession, book: models.Book, *starts: int) -> None:
    """A highlight five characters long at each start, its text naming the start."""
    for start in starts:
        await create_test_highlight(
            db_session,
            book,
            book.user_id,
            text=f"Starts at {start}",
            datetime_str="2024-01-15 10:30:00",
            offsets=CharacterRange(CharacterOffset(start), CharacterOffset(start + 5)),
        )


async def session_highlights(client: AsyncClient, book: models.Book) -> dict[int, list[str]]:
    """The texts of the highlights linked to each of the book's sessions, by session id."""
    response = await client.get(f"/api/v1/books/{book.id}/reading_sessions")
    assert response.status_code == status.HTTP_200_OK, response.text
    return {
        session["id"]: [highlight["text"] for highlight in session["highlights"]]
        for session in response.json()["items"]
    }


# Pages of minimal.epub, as [start, end) Character Offsets.
CH1_P1_PAGE = (CH1_P1, "/body/DocFragment[1]/body/div/p[2]/text().0")  # [11, 44)
CH1_P2_PAGE = ("/body/DocFragment[1]/body/div/p[2]/text().0", PLACEABLE_START)  # [44, 103)
CH2_P1_PAGE = ("/body/DocFragment[2]/body/div/p[1]/text().0", CH2_P1_END)  # [193, 225)


class TestLinkingHighlightsToPushedSessions:
    """A pushed session takes the highlights whose start lies on one of its Page Views."""

    async def push_session(self, plugin_client: AsyncClient, *page_views: dict[str, Any]) -> None:
        response = await push_sessions(
            plugin_client,
            pushed_session(
                "2024-01-15T10:00:00Z", "2024-01-15T11:00:00Z", page_views=list(page_views)
            ),
        )
        assert response.status_code == status.HTTP_200_OK, response.text
        assert response.json()["created_count"] == 1

    async def linked(self, client: AsyncClient, book: models.Book) -> list[str]:
        [highlights] = (await session_highlights(client, book)).values()
        return highlights

    async def test_a_reading_session_that_flips_back_links_only_the_page_views_it_showed(
        self,
        plugin_client: AsyncClient,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
    ) -> None:
        await highlights_starting_at(db_session, test_book, 20, 60, 120, 150, 200)

        await self.push_session(
            plugin_client,
            page_view(*CH2_P1_PAGE, shown_at="10:05:00"),
            page_view(*CH1_P1_PAGE, shown_at="10:40:00"),
        )

        assert await self.linked(client, test_book) == ["Starts at 20", "Starts at 200"]

    async def test_a_page_view_holds_the_highlight_starting_at_its_start_not_at_its_end(
        self,
        plugin_client: AsyncClient,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
    ) -> None:
        await highlights_starting_at(db_session, test_book, 43, 44, 102, 103)

        await self.push_session(plugin_client, page_view(*CH1_P2_PAGE))

        assert await self.linked(client, test_book) == ["Starts at 44", "Starts at 102"]

    async def test_a_page_view_flicked_past_still_links_its_highlights(
        self,
        plugin_client: AsyncClient,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
    ) -> None:
        await highlights_starting_at(db_session, test_book, 20, 200)

        await self.push_session(
            plugin_client,
            page_view(*CH1_P1_PAGE, shown_at="10:05:00", duration_seconds=600),
            page_view(*CH2_P1_PAGE, shown_at="10:20:00", duration_seconds=0),
        )

        assert await self.linked(client, test_book) == ["Starts at 20", "Starts at 200"]

    async def test_a_highlight_deleted_when_the_reading_session_was_pushed_shows_on_it_once_revived(
        self,
        plugin_client: AsyncClient,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
    ) -> None:
        deleted = await create_test_highlight(
            db_session,
            test_book,
            test_book.user_id,
            text="Revived",
            datetime_str="2024-01-15 10:30:00",
            deleted_at=datetime(2024, 1, 15, 10, 45, tzinfo=UTC),
            offsets=CharacterRange(CharacterOffset(20), CharacterOffset(25)),
        )
        await self.push_session(plugin_client, page_view(*CH1_P1_PAGE))
        assert await self.linked(client, test_book) == []

        deleted.deleted_at = None
        await db_session.commit()

        assert await self.linked(client, test_book) == ["Revived"]

    async def test_highlights_of_another_book_are_not_linked(
        self,
        plugin_client: AsyncClient,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
    ) -> None:
        other_book = await create_test_book(
            db_session, user_id=DEFAULT_USER_ID, title="Other", ereader_book_id="other-book"
        )
        await highlights_starting_at(db_session, other_book, 20)
        await highlights_starting_at(db_session, test_book, 30)

        await self.push_session(plugin_client, page_view(*CH1_P1_PAGE))

        assert await self.linked(client, test_book) == ["Starts at 30"]
