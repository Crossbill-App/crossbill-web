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
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects import CharacterOffset
from tests.conftest import (
    EREADER_CLIENT_BOOK_ID,
    MINIMAL_EPUB,
    MINIMUM_SESSION_SECONDS,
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

# The starts of chapter one's and chapter two's first paragraphs. Where a session
# stopped is a caret at one of them rather than a selection.
SESSION_START = "/body/DocFragment[1]/body/div/p[1]/text().0"
SESSION_START_SELECTOR = "#intro > p:nth-child(2)"
SESSION_END = "/body/DocFragment[2]/body/div/p[1]/text().0"
SESSION_END_SELECTOR = "#second > p:nth-child(2)"
CH2_P1_END = "/body/DocFragment[2]/body/div/p[1]/text().32"

# The starts of chapter one's first and fourth paragraphs, at offsets 11 and 136.
CH1_P1 = "/body/DocFragment[1]/body/div/p[1]/text().0"
CH1_P4 = "/body/DocFragment[1]/body/div/p[4]/text().0"
CH1_P4_END = "/body/DocFragment[1]/body/div/p[4]/text().31"

# From chapter one's last paragraph into chapter two: offsets 136 to 225, and no
# single Locator, since a Locator addresses one document.
ACROSS_DOCUMENTS_TEXT = "Nothing else in the house moved until morning. Chapter Two Morning"


def offsets(
    row: models.Highlight | models.PageView | models.Chapter,
) -> tuple[CharacterOffset | None, CharacterOffset | None]:
    return row.start_offset, row.end_offset


def at(start: int, end: int) -> tuple[CharacterOffset, CharacterOffset]:
    return CharacterOffset(start), CharacterOffset(end)


# Three sessions that no two of stop at the same place, so a write that crossed one
# session's key with another's would land a selector these assertions reject.
THREE_STOPS = [
    ("kobo-1", PLACEABLE_START, PLACEABLE_END, "#intro > p:nth-child(4)"),
    (
        "kobo-2",
        CH1_P4,
        CH1_P4_END,
        "#intro > p:nth-child(5)",
    ),
    ("kobo-3", SESSION_END, CH2_P1_END, SESSION_END_SELECTOR),
]

# Four ranges spread over both chapters, which one parse of the book covers.
FOUR_PLACEABLE = [
    (PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
    (
        PAGELESS_TEXT,
        CH1_P4,
        CH1_P4_END,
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


async def ids_without_locator(db_session: AsyncSession) -> list[int]:
    """The highlights whose Locator is SQL NULL, which a JSON null is not."""
    rows = await db_session.scalars(
        select(models.Highlight.id).where(models.Highlight.locator.is_(None))
    )
    return list(rows)


def page_view(
    start_xpoint: str,
    end_xpoint: str,
    shown_at: str = "10:05:00",
    duration_seconds: int = MINIMUM_SESSION_SECONDS,
) -> dict[str, Any]:
    """One Page View as the plugin sends it, shown at ``shown_at`` on 2024-01-15."""
    return {
        "start_xpoint": start_xpoint,
        "end_xpoint": end_xpoint,
        "shown_at": f"2024-01-15T{shown_at}Z",
        "duration_seconds": duration_seconds,
    }


# Chapter one's first paragraph to chapter two's; a session of it alone stops at offset 11.
ACROSS_CHAPTERS = page_view(SESSION_START, SESSION_END)


def reading_session(device_id: str, *page_views: dict[str, Any]) -> dict[str, Any]:
    """One session as the plugin sends it, an hour long, showing ``ACROSS_CHAPTERS`` when
    no Page View is given."""
    return {
        "start_time": "2024-01-15T10:00:00Z",
        "end_time": "2024-01-15T11:00:00Z",
        "device_id": device_id,
        "page_views": list(page_views or [ACROSS_CHAPTERS]),
    }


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


async def test_a_derivation_that_raises_fails_the_sync_and_stores_no_highlight(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
    broken_locators: ObservedBookLocations,
) -> None:
    await upload_epub(plugin_client)

    with pytest.raises(RuntimeError, match="the derivation broke"):
        await sync(plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)])

    count = await db_session.scalar(select(func.count()).select_from(models.Highlight))
    assert count == 0


async def test_a_failed_sync_leaves_the_stored_highlights_as_they_were(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    """The Locators are derived before the sync applies the device's edits."""
    await upload_epub(plugin_client)
    await sync(plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)])
    edited = highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END) | {
        "note": "Written on the device since",
        "datetime_updated": "2024-01-16 09:00:00",
    }

    with (
        observing_book_locations(ObservedBookLocations(failing=True)),
        pytest.raises(RuntimeError, match="the derivation broke"),
    ):
        await sync(plugin_client, [edited, highlight(ACROSS_DOCUMENTS_TEXT, CH1_P4, CH2_P1_END)])

    assert (await stored(db_session, PLACEABLE_TEXT)).koreader_note is None


async def test_a_highlight_whose_ends_lie_in_two_spine_documents_is_stored_with_its_offsets_and_no_locator(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    """Synced beside one that has a Locator, and it alone is stored without."""
    await upload_epub(plugin_client)

    response = await sync(
        plugin_client,
        [
            highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
            highlight(ACROSS_DOCUMENTS_TEXT, CH1_P4, CH2_P1_END),
        ],
    )

    assert response.status_code == 200, response.text
    assert response.json()["highlights_created"] == 2
    row = await stored(db_session, ACROSS_DOCUMENTS_TEXT)
    assert offsets(row) == at(136, 225)
    assert await ids_without_locator(db_session) == [row.id]


async def test_a_resynced_highlight_without_a_locator_is_not_derived_again(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
    observed_book_locations: ObservedBookLocations,
) -> None:
    await upload_epub(plugin_client)
    await sync(plugin_client, [highlight(ACROSS_DOCUMENTS_TEXT, CH1_P4, CH2_P1_END)])
    observed_book_locations.opened.clear()

    response = await sync(plugin_client, [highlight(ACROSS_DOCUMENTS_TEXT, CH1_P4, CH2_P1_END)])

    assert response.status_code == 200, response.text
    assert response.json()["highlights_skipped"] == 1
    assert observed_book_locations.locator_calls == 0
    assert (await stored(db_session, ACROSS_DOCUMENTS_TEXT)).locator is None


async def test_where_a_synced_session_stopped_is_placed(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    """The stop is the start of the Page View shown last, not of the one sent last."""
    await upload_epub(plugin_client)

    response = await sync_sessions(
        plugin_client,
        [
            reading_session(
                "kobo-1",
                page_view(SESSION_END, CH2_P1_END, shown_at="10:40:00"),
                page_view(SESSION_START, PLACEABLE_END, shown_at="10:10:00"),
            )
        ],
    )

    assert response.status_code == 200, response.text
    row = await stored_session(db_session, "kobo-1")
    assert row.end_locator["href"] == "OEBPS/chapter2.xhtml"
    assert row.end_locator["locations"]["cssSelector"] == SESSION_END_SELECTOR
    assert 0.0 < row.end_locator["locations"]["progression"] < 1.0
    assert row.end_locator["text"]["highlight"] == ""


async def test_a_sync_parses_the_book_once_for_where_every_session_stopped(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
    observed_book_locations: ObservedBookLocations,
) -> None:
    await upload_epub(plugin_client)
    observed_book_locations.opened.clear()

    response = await sync_sessions(
        plugin_client,
        [reading_session(device, page_view(start, end)) for device, start, end, _ in THREE_STOPS],
    )

    assert response.status_code == 200, response.text
    assert response.json()["created_count"] == 3
    assert observed_book_locations.opens == 1
    for device, _, _, selector in THREE_STOPS:
        row = await stored_session(db_session, device)
        assert row.end_locator is not None
        assert row.end_locator["locations"]["cssSelector"] == selector


async def test_a_session_whose_page_views_the_epub_cannot_place_is_refused_beside_one_that_is(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await sync_sessions(
        plugin_client,
        [
            reading_session("kobo-1"),
            reading_session("kobo-2", page_view(UNPLACEABLE_START, UNPLACEABLE_END)),
        ],
    )

    assert response.status_code == 200, response.text
    assert (response.json()["created_count"], response.json()["refused_count"]) == (1, 1)
    assert (await stored_session(db_session, "kobo-1")).end_locator is not None
    devices = (await db_session.scalars(select(models.ReadingSession.device_id))).all()
    assert devices == ["kobo-1"]
