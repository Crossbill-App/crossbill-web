"""Tests for the two ingest paths that derive a Readium Locator and store it.

The KOReader highlight sync and the reading-session sync. A locator has no read
route until R4.3 (#829), so every assertion here is against the stored row.

The fixture book is ``tests/fixtures/minimal.epub``, and the xpointers below are
the ones the adapter's own tests verified against it.
"""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects import CharacterOffset
from tests.conftest import (
    EREADER_CLIENT_BOOK_ID,
    MINIMAL_EPUB,
    observing_book_locations,
    upload_epub,
)
from tests.epub_builders import with_member
from tests.fakes import ObservedBookLocations

# An HTML-style <br> in chapter two: ebooklib and the Readium parser read past it,
# and the Character Offset library refuses the book.
NOT_WELL_FORMED_EPUB = with_member(
    MINIMAL_EPUB, "OEBPS/chapter2.xhtml", lambda content: content.replace(b"</h1>", b"<br></h1>")
)

# The second of the two identical paragraphs of chapter one: #intro's children
# are h1, p, p, p, p, so it is nth-child(4) rather than nth-child(2).
PLACEABLE_TEXT = "The lantern went out at midnight"
PLACEABLE_START = "/body/DocFragment[1]/body/div/p[3]/text().0"
PLACEABLE_END = "/body/DocFragment[1]/body/div/p[3]/text().32"
PLACEABLE_SELECTOR = "#intro > p:nth-child(4)"

UNPLACEABLE_TEXT = "A passage of a chapter this book does not have"
UNPLACEABLE_START = "/body/DocFragment[9]/body/div/p[1]/text().0"
UNPLACEABLE_END = "/body/DocFragment[9]/body/div/p[1]/text().5"

PAGELESS_TEXT = "Nothing else in the house moved"

# A session's two endpoints are carets rather than a selection: where the reader
# started and where they stopped, one chapter apart.
SESSION_START = "/body/DocFragment[1]/body/div/p[1]/text().0"
SESSION_START_SELECTOR = "#intro > p:nth-child(2)"
SESSION_END = "/body/DocFragment[2]/body/div/p[1]/text().0"
SESSION_END_SELECTOR = "#second > p:nth-child(2)"

# The starts of chapter one's first and fourth paragraphs, at offsets 11 and 136.
CH1_P1 = "/body/DocFragment[1]/body/div/p[1]/text().0"
CH1_P4 = "/body/DocFragment[1]/body/div/p[4]/text().0"


def offsets(
    row: models.Highlight | models.ReadingSession | models.PageView | models.Chapter,
) -> tuple[CharacterOffset | None, CharacterOffset | None]:
    return row.start_offset, row.end_offset


def at(start: int, end: int) -> tuple[CharacterOffset, CharacterOffset]:
    return CharacterOffset(start), CharacterOffset(end)


# Three sessions that no two of share an endpoint, so a write that crossed one
# session's key with another's would land a selector these assertions reject.
THREE_SPANS = [
    (
        "kobo-1",
        SESSION_START,
        "/body/DocFragment[1]/body/div/p[3]/text().0",
        SESSION_START_SELECTOR,
        "#intro > p:nth-child(4)",
    ),
    (
        "kobo-2",
        "/body/DocFragment[1]/body/div/p[3]/text().0",
        "/body/DocFragment[1]/body/div/p[4]/text().0",
        "#intro > p:nth-child(4)",
        "#intro > p:nth-child(5)",
    ),
    (
        "kobo-3",
        "/body/DocFragment[2]/body/div/h1/text().0",
        SESSION_END,
        "#second > h1:nth-child(1)",
        SESSION_END_SELECTOR,
    ),
]

# Four ranges spread over both chapters, which one parse of the book covers.
FOUR_PLACEABLE = [
    (PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
    (
        PAGELESS_TEXT,
        "/body/DocFragment[1]/body/div/p[4]/text().0",
        "/body/DocFragment[1]/body/div/p[4]/text().31",
    ),
    (
        "Morning arrived without ceremony",
        "/body/DocFragment[2]/body/div/p[1]/text().0",
        "/body/DocFragment[2]/body/div/p[1]/text().32",
    ),
    (
        "Chapter Two",
        "/body/DocFragment[2]/body/div/h1/text().0",
        "/body/DocFragment[2]/body/div/h1/text().11",
    ),
]


@pytest.fixture
def broken_locators() -> Iterator[ObservedBookLocations]:
    """Every Locator derivation raises, as an unforeseen bug in it would."""
    with observing_book_locations(ObservedBookLocations(failing=True)) as service:
        yield service


def highlight(text: str, start: str, end: str) -> dict[str, Any]:
    """One highlight as the plugin sends it."""
    return {
        "text": text,
        "page": 1,
        "datetime": "2024-01-15 14:30:22",
        "start_xpoint": start,
        "end_xpoint": end,
    }


async def sync(plugin_client: AsyncClient, highlights: list[dict[str, Any]]) -> Response:
    return await plugin_client.post(
        "/api/v1/highlights/sync",
        json={"client_book_id": EREADER_CLIENT_BOOK_ID, "highlights": highlights},
    )


async def stored(db_session: AsyncSession, text: str) -> models.Highlight:
    db_session.expire_all()
    result = await db_session.execute(select(models.Highlight).filter_by(text=text))
    return result.scalar_one()


def reading_session(
    device_id: str,
    start_xpoint: str | None = SESSION_START,
    end_xpoint: str | None = SESSION_END,
) -> dict[str, Any]:
    """One session as the plugin sends it, an hour long so the duration filter keeps it.

    The pages are what keep an xpointless session: with nothing to resolve, the
    same-start-and-end filter falls back to comparing the raw pages.
    """
    payload: dict[str, Any] = {
        "start_time": "2024-01-15T10:00:00Z",
        "end_time": "2024-01-15T11:00:00Z",
        "start_page": 1,
        "end_page": 5,
        "device_id": device_id,
    }
    if start_xpoint and end_xpoint:
        payload["start_xpoint"] = start_xpoint
        payload["end_xpoint"] = end_xpoint
    return payload


async def sync_sessions(plugin_client: AsyncClient, sessions: list[dict[str, Any]]) -> Response:
    return await plugin_client.post(
        "/api/v1/reading_sessions/sync",
        json={"client_book_id": EREADER_CLIENT_BOOK_ID, "sessions": sessions},
    )


async def stored_session(db_session: AsyncSession, device_id: str) -> models.ReadingSession:
    db_session.expire_all()
    result = await db_session.execute(select(models.ReadingSession).filter_by(device_id=device_id))
    return result.scalar_one()


async def test_a_synced_highlight_is_placed_against_the_books_epub(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await sync(
        plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)]
    )

    assert response.status_code == 200, response.text
    row = await stored(db_session, PLACEABLE_TEXT)
    assert row.locator is not None
    assert row.locator["href"] == "OEBPS/chapter1.xhtml"
    assert row.locator["type"] == "application/xhtml+xml"
    assert row.locator["locations"]["cssSelector"] == PLACEABLE_SELECTOR
    assert 0.0 < row.locator["locations"]["progression"] < 1.0
    assert row.locator["text"]["highlight"] == PLACEABLE_TEXT


async def test_a_sync_parses_the_book_once_for_all_of_its_highlights(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
    observed_book_locations: ObservedBookLocations,
) -> None:
    await upload_epub(plugin_client)
    observed_book_locations.opened.clear()

    response = await sync(
        plugin_client, [highlight(text, start, end) for text, start, end in FOUR_PLACEABLE]
    )

    assert response.status_code == 200, response.text
    assert observed_book_locations.opens == 1
    for text, _, _ in FOUR_PLACEABLE:
        assert (await stored(db_session, text)).locator is not None


async def test_a_derivation_that_raises_does_not_fail_the_sync(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
    broken_locators: ObservedBookLocations,
) -> None:
    await upload_epub(plugin_client)

    response = await sync(
        plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)]
    )

    assert response.status_code == 200, response.text
    assert response.json()["highlights_created"] == 1
    row = await stored(db_session, PLACEABLE_TEXT)
    assert row.locator is None


async def test_both_endpoints_of_a_synced_session_are_placed(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await sync_sessions(plugin_client, [reading_session("kobo-1")])

    assert response.status_code == 200, response.text
    row = await stored_session(db_session, "kobo-1")
    assert row.start_locator is not None
    assert row.start_locator["href"] == "OEBPS/chapter1.xhtml"
    assert row.start_locator["locations"]["cssSelector"] == SESSION_START_SELECTOR
    assert 0.0 < row.start_locator["locations"]["progression"] < 1.0
    assert row.start_locator["text"]["highlight"] == ""
    assert row.end_locator is not None
    assert row.end_locator["href"] == "OEBPS/chapter2.xhtml"
    assert row.end_locator["locations"]["cssSelector"] == SESSION_END_SELECTOR
    assert 0.0 < row.end_locator["locations"]["progression"] < 1.0
    assert row.end_locator["text"]["highlight"] == ""


async def test_a_session_derivation_that_raises_does_not_fail_the_sync(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
    broken_locators: ObservedBookLocations,
) -> None:
    await upload_epub(plugin_client)

    response = await sync_sessions(plugin_client, [reading_session("kobo-1")])

    assert response.status_code == 200, response.text
    assert response.json()["created_count"] == 1
    row = await stored_session(db_session, "kobo-1")
    assert row.start_locator is None
    assert row.end_locator is None


async def test_a_sync_parses_the_book_once_for_every_sessions_endpoints(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
    observed_book_locations: ObservedBookLocations,
) -> None:
    await upload_epub(plugin_client)
    observed_book_locations.opened.clear()

    response = await sync_sessions(
        plugin_client,
        [reading_session(device, start, end) for device, start, end, _, _ in THREE_SPANS],
    )

    assert response.status_code == 200, response.text
    assert response.json()["created_count"] == 3
    assert observed_book_locations.opens == 1
    for device, _, _, start_selector, end_selector in THREE_SPANS:
        row = await stored_session(db_session, device)
        assert row.start_locator is not None
        assert row.start_locator["locations"]["cssSelector"] == start_selector
        assert row.end_locator is not None
        assert row.end_locator["locations"]["cssSelector"] == end_selector


async def test_a_session_with_no_xpoints_syncs_unplaced_beside_one_that_is_placed(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await sync_sessions(
        plugin_client,
        [reading_session("kobo-1"), reading_session("kobo-2", start_xpoint=None, end_xpoint=None)],
    )

    assert response.status_code == 200, response.text
    assert response.json()["created_count"] == 2
    assert (await stored_session(db_session, "kobo-1")).end_locator is not None
    unplaced = await stored_session(db_session, "kobo-2")
    assert unplaced.start_locator is None
    assert unplaced.end_locator is None


async def test_an_endpoint_the_epub_cannot_place_is_stored_null_beside_one_that_is(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await sync_sessions(
        plugin_client, [reading_session("kobo-1", end_xpoint=UNPLACEABLE_START)]
    )

    assert response.status_code == 200, response.text
    row = await stored_session(db_session, "kobo-1")
    assert row.start_locator is not None
    assert row.start_locator["locations"]["cssSelector"] == SESSION_START_SELECTOR
    assert row.end_locator is None
