"""The Character Offsets the KOReader syncs store beside the xpoints they receive.

The book is ``minimal.epub``. Chapter one's text runs "Chapter One" (0-11), then
four paragraphs of 33, 59, 33 and 46 characters starting at 11, 44, 103 and 136;
chapter two's starts at 182 with "Chapter Two", its first paragraph at 193.
No response carries an offset, so every assertion reads the stored row.
"""

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from src.domain.common.value_objects import CharacterOffset
from tests.conftest import create_test_book, create_test_highlight
from tests.test_locator_ingest import (
    CLIENT_BOOK_ID,
    PAGELESS_TEXT,
    PLACEABLE_END,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    SESSION_END,
    SESSION_START,
    UNPLACEABLE_END,
    UNPLACEABLE_START,
    UNPLACEABLE_TEXT,
    highlight,
    reading_session,
    stored,
    stored_session,
    sync,
    sync_sessions,
    upload_epub,
)

CH1_P1 = "/body/DocFragment[1]/body/div/p[1]/text().0"
CH1_P4 = "/body/DocFragment[1]/body/div/p[4]/text().0"


def offsets(
    row: models.Highlight | models.ReadingSession,
) -> tuple[CharacterOffset | None, CharacterOffset | None]:
    return row.start_offset, row.end_offset


def at(start: int, end: int) -> tuple[CharacterOffset, CharacterOffset]:
    return CharacterOffset(start), CharacterOffset(end)


@pytest.fixture
async def book_id(plugin_client: AsyncClient, storage_dir: Path) -> int:
    return await upload_epub(plugin_client)


@pytest.fixture
async def book_without_epub(db_session: AsyncSession, test_user: models.User) -> models.Book:
    return await create_test_book(
        db_session=db_session,
        user_id=test_user.id,
        title="Never Uploaded",
        client_book_id=CLIENT_BOOK_ID,
    )


async def test_a_synced_highlight_stores_the_characters_it_spans(
    plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    response = await sync(
        plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)]
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    # Chapter one's third paragraph, 32 characters into it.
    assert offsets(await stored(db_session, PLACEABLE_TEXT)) == at(103, 135)


async def test_recolouring_a_highlight_on_the_web_keeps_its_offsets(
    client: AsyncClient, plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    await sync(plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)])
    row = await stored(db_session, PLACEABLE_TEXT)

    response = await client.patch(
        f"/api/v1/books/{book_id}/highlights/{row.id}/color", json={"device_color": "red"}
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    assert offsets(await stored(db_session, PLACEABLE_TEXT)) == at(103, 135)


async def test_a_highlight_with_a_page_and_no_xpoints_stores_no_offsets(
    plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    response = await sync(plugin_client, [highlight(PAGELESS_TEXT)])

    assert response.status_code == status.HTTP_200_OK, response.text
    row = await stored(db_session, PAGELESS_TEXT)
    assert row.page == 1
    assert offsets(row) == (None, None)


async def test_a_highlight_whose_xpoints_name_no_place_in_the_book_is_stored_without_offsets(
    plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    response = await sync(
        plugin_client, [highlight(UNPLACEABLE_TEXT, UNPLACEABLE_START, UNPLACEABLE_END)]
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    row = await stored(db_session, UNPLACEABLE_TEXT)
    assert row.start_xpoint == UNPLACEABLE_START
    assert offsets(row) == (None, None)


async def test_a_duplicate_that_gains_xpoints_gains_their_offsets_too(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    book_id: int,
) -> None:
    book = await db_session.get_one(models.Book, book_id)
    await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=test_user.id,
        text=PLACEABLE_TEXT,
        datetime_str="2024-01-15 14:30:22",
    )

    response = await sync(
        plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)]
    )

    assert response.json()["highlights_created"] == 0
    assert offsets(await stored(db_session, PLACEABLE_TEXT)) == at(103, 135)


async def test_a_synced_session_stores_where_it_began_and_where_it_ended(
    plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    response = await sync_sessions(plugin_client, [reading_session("kobo-1")])

    assert response.status_code == status.HTTP_200_OK, response.text
    # Chapter one's first paragraph to chapter two's.
    assert offsets(await stored_session(db_session, "kobo-1")) == at(11, 193)


async def test_a_session_that_ended_behind_where_it_began_keeps_both_ends(
    plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    response = await sync_sessions(plugin_client, [reading_session("kobo-1", CH1_P4, CH1_P1)])

    assert response.status_code == status.HTTP_200_OK, response.text
    assert offsets(await stored_session(db_session, "kobo-1")) == at(136, 11)


async def test_a_session_with_an_end_the_book_lacks_is_stored_without_offsets(
    plugin_client: AsyncClient, db_session: AsyncSession, book_id: int
) -> None:
    response = await sync_sessions(
        plugin_client, [reading_session("kobo-1", SESSION_START, UNPLACEABLE_START)]
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    row = await stored_session(db_session, "kobo-1")
    assert row.end_xpoint == UNPLACEABLE_START
    assert offsets(row) == (None, None)


async def test_a_highlight_sync_for_a_book_with_no_epub_is_refused_and_changes_nothing(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    book_without_epub: models.Book,
) -> None:
    kept_id = (
        await create_test_highlight(
            db_session=db_session,
            book=book_without_epub,
            user_id=test_user.id,
            text=PAGELESS_TEXT,
            datetime_str="2024-01-15 14:30:22",
        )
    ).id

    response = await plugin_client.post(
        "/api/v1/highlights/sync",
        json={
            "client_book_id": CLIENT_BOOK_ID,
            "highlights": [
                {**highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END), "color": "red"}
            ],
            "removed_ids": [kept_id],
        },
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    db_session.expire_all()
    assert (await db_session.scalars(select(models.Highlight.text))).all() == [PAGELESS_TEXT]
    assert (await db_session.get_one(models.Highlight, kept_id)).removed_from_devices_at is None
    assert (await db_session.scalars(select(models.HighlightStyle.id))).all() == []


async def test_a_session_sync_for_a_book_with_no_epub_is_refused_and_stores_nothing(
    plugin_client: AsyncClient, db_session: AsyncSession, book_without_epub: models.Book
) -> None:
    response = await sync_sessions(
        plugin_client, [reading_session("kobo-1", SESSION_START, SESSION_END)]
    )

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    assert (await db_session.scalars(select(models.ReadingSession.id))).all() == []
