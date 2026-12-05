"""Page Views synced from KOReader inside each session of ``/reading_sessions/sync``.

The fixture book is ``minimal.epub``. ``reading_session`` spans 10:00 to 11:00
on 2024-01-15.
"""

from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.config import get_settings
from src.domain.common.value_objects import CharacterOffset
from tests.test_locator_ingest import (
    CH1_P1,
    NOT_WELL_FORMED_EPUB,
    SESSION_START_SELECTOR,
    UNPLACEABLE_START,
    page_view,
    reading_session,
    sync_sessions,
)

CH1_P3_END = "/body/DocFragment[1]/body/div/p[3]/text().32"
CH1_P4 = "/body/DocFragment[1]/body/div/p[4]/text().10"
CH2_P1 = "/body/DocFragment[2]/body/div/p[1]/text().5"
DAY_SECONDS = 24 * 60 * 60


async def stored_page_views(db_session: AsyncSession) -> list[models.PageView]:
    db_session.expire_all()
    result = await db_session.scalars(select(models.PageView).order_by(models.PageView.shown_at))
    return list(result.all())


async def session_id_of(db_session: AsyncSession, device_id: str) -> int:
    return await db_session.scalar(
        select(models.ReadingSession.id).filter_by(device_id=device_id)
    ) or pytest.fail(f"no session from {device_id}")


async def test_a_synced_page_view_is_stored_with_its_character_offsets(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    response = await sync_sessions(
        plugin_client,
        [reading_session("kobo-1", page_view(CH1_P1, CH1_P3_END, "10:05:00", 42))],
    )

    assert response.status_code == 200, response.text
    assert response.json()["created_count"] == 1
    [stored] = await stored_page_views(db_session)
    assert stored.reading_session_id == await session_id_of(db_session, "kobo-1")
    assert (stored.start_xpoint, stored.end_xpoint) == (CH1_P1, CH1_P3_END)
    assert (stored.start_offset, stored.end_offset) == (CharacterOffset(11), CharacterOffset(135))
    assert stored.shown_at.replace(tzinfo=UTC) == datetime(2024, 1, 15, 10, 5, tzinfo=UTC)
    assert stored.duration_ms == 42_000


@pytest.mark.parametrize("page_views", [None, []], ids=["missing", "empty"])
async def test_a_session_without_page_views_is_unprocessable_and_nothing_is_stored(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    uploaded_book_id: int,
    page_views: list[Any] | None,
) -> None:
    pageless = {
        key: value for key, value in reading_session("kobo-1").items() if key != "page_views"
    }
    if page_views is not None:
        pageless["page_views"] = page_views

    response = await sync_sessions(plugin_client, [reading_session("kobo-2"), pageless])

    assert response.status_code == 422, response.text
    assert await db_session.scalar(select(models.ReadingSession.id)) is None


async def test_page_views_reaching_past_the_sessions_ends_are_kept(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    response = await sync_sessions(
        plugin_client,
        [
            reading_session(
                "kobo-1",
                page_view(CH1_P1, CH1_P3_END, "09:59:00", 30),
                page_view(CH1_P4, CH2_P1, "10:59:30", 60),
            )
        ],
    )

    assert response.status_code == 200, response.text
    assert [
        (p.shown_at.replace(tzinfo=UTC).strftime("%H:%M:%S"), p.duration_ms)
        for p in await stored_page_views(db_session)
    ] == [("09:59:00", 30_000), ("10:59:30", 60_000)]


async def test_page_views_off_the_book_or_lasting_over_a_day_are_dropped_and_the_sync_succeeds(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    response = await sync_sessions(
        plugin_client,
        [
            reading_session(
                "kobo-1",
                page_view(UNPLACEABLE_START, CH1_P4, "10:30:00", 30),
                page_view(CH1_P4, CH1_P1, "10:40:00", 30),
                page_view(CH1_P1, CH1_P3_END, "10:41:00", -5),
                page_view(CH1_P1, CH1_P3_END, "10:42:00", DAY_SECONDS),
                page_view(CH1_P1, CH1_P3_END, "10:43:00", DAY_SECONDS + 1),
                page_view(CH1_P1, CH1_P3_END, "10:44:00", 10**15),
            )
        ],
    )

    assert response.status_code == 200, response.text
    assert response.json()["created_count"] == 1
    assert [
        (p.shown_at.replace(tzinfo=UTC).strftime("%H:%M:%S"), p.duration_ms)
        for p in await stored_page_views(db_session)
    ] == [("10:42:00", DAY_SECONDS * 1000)]


async def test_a_session_sent_twice_in_one_sync_is_stored_as_its_first_copy(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    response = await sync_sessions(
        plugin_client,
        [
            reading_session("kobo-1", page_view(CH1_P1, CH1_P3_END, "10:05:00", 42)),
            reading_session("kobo-1", page_view(CH1_P3_END, CH1_P4, "10:06:00", 20)),
        ],
    )

    assert response.status_code == 200, response.text
    assert (response.json()["created_count"], response.json()["skipped_duplicate_count"]) == (1, 1)
    assert [p.duration_ms for p in await stored_page_views(db_session)] == [42_000]
    stored = await db_session.scalar(select(models.ReadingSession).filter_by(device_id="kobo-1"))
    assert stored is not None
    assert stored.end_xpoint == CH1_P1
    assert stored.end_locator is not None
    assert stored.end_locator["locations"]["cssSelector"] == SESSION_START_SELECTOR


async def test_a_session_too_short_to_store_takes_its_page_views_with_it(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    start = datetime(2024, 1, 15, 10, tzinfo=UTC)
    too_short = timedelta(seconds=get_settings().MINIMUM_READING_SESSION_DURATION - 1)
    short = {
        **reading_session("kobo-1", page_view(CH1_P1, CH1_P3_END, "10:00:00", 1)),
        "end_time": (start + too_short).isoformat(),
    }

    response = await sync_sessions(plugin_client, [short])

    assert response.status_code == 200, response.text
    assert (response.json()["created_count"], response.json()["refused_count"]) == (0, 1)
    assert await stored_page_views(db_session) == []


async def test_a_resynced_session_adds_no_page_views(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    first = page_view(CH1_P1, CH1_P3_END, "10:05:00", 42)
    await sync_sessions(plugin_client, [reading_session("kobo-1", first)])

    response = await sync_sessions(
        plugin_client,
        [
            reading_session("kobo-1", first, page_view(CH1_P3_END, CH1_P4, "10:06:00", 20)),
            reading_session("kobo-2", page_view(CH1_P4, CH2_P1, "10:07:00", 25)),
        ],
    )

    assert response.status_code == 200, response.text
    assert response.json()["skipped_duplicate_count"] == 1
    assert [(p.reading_session_id, p.duration_ms) for p in await stored_page_views(db_session)] == [
        (await session_id_of(db_session, "kobo-1"), 42_000),
        (await session_id_of(db_session, "kobo-2"), 25_000),
    ]


async def test_deleting_the_book_removes_its_page_views(
    plugin_client: AsyncClient, client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    await sync_sessions(
        plugin_client, [reading_session("kobo-1", page_view(CH1_P1, CH1_P3_END, "10:05:00", 42))]
    )
    assert len(await stored_page_views(db_session)) == 1

    response = await client.delete(f"/api/v1/books/{uploaded_book_id}")

    assert response.status_code == 204, response.text
    assert await stored_page_views(db_session) == []


async def test_a_sync_for_a_book_whose_stored_epub_cannot_be_read_fails_and_stores_nothing(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int, storage_dir: Path
) -> None:
    book = await db_session.get_one(models.Book, uploaded_book_id)
    assert book.ebook_file is not None
    (storage_dir / book.ebook_file).write_bytes(NOT_WELL_FORMED_EPUB)

    response = await sync_sessions(
        plugin_client,
        [reading_session("kobo-1", page_view(CH1_P1, CH1_P3_END, "10:05:00", 42))],
    )

    assert response.status_code == 500
    assert await db_session.scalar(select(models.ReadingSession.id)) is None
    assert await stored_page_views(db_session) == []
