"""The two KOReader Pushes place what they store against the book's EPUB, and derive
no Readium Locator: the Web Reader derives one when it reads.

The fixture book is ``tests/fixtures/minimal.epub``, and the xpoints below are
the ones the adapter's own tests verified against it.
"""

from collections.abc import MutableMapping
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
    MINIMUM_READING_TIME_SECONDS,
    upload_epub,
)
from tests.epub_builders import with_member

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

# The starts of chapter one's and chapter two's first paragraphs. Where a session
# stopped is a caret at one of them rather than a selection.
SESSION_START = "/body/DocFragment[1]/body/div/p[1]/text().0"
SESSION_END = "/body/DocFragment[2]/body/div/p[1]/text().0"
SESSION_END_SELECTOR = "#second > p:nth-child(2)"
CH2_P1_END = "/body/DocFragment[2]/body/div/p[1]/text().32"

# The starts of chapter one's first and fourth paragraphs, at offsets 11 and 136.
CH1_P1 = "/body/DocFragment[1]/body/div/p[1]/text().0"
CH1_P4 = "/body/DocFragment[1]/body/div/p[4]/text().0"
CH1_P4_END = "/body/DocFragment[1]/body/div/p[4]/text().31"
CH1_P4_SELECTOR = "#intro > p:nth-child(5)"

# From chapter one's last paragraph into chapter two: offsets 136 to 225, and no
# single Locator, since a Locator addresses one document.
ACROSS_DOCUMENTS_TEXT = "Nothing else in the house moved until morning. Chapter Two Morning"


def offsets(
    row: models.Highlight | models.PageView | models.Chapter,
) -> tuple[CharacterOffset | None, CharacterOffset | None]:
    return row.start_offset, row.end_offset


def at(start: int, end: int) -> tuple[CharacterOffset, CharacterOffset]:
    return CharacterOffset(start), CharacterOffset(end)


def highlight(text: str, start: str, end: str) -> dict[str, Any]:
    """One highlight as the plugin sends it."""
    return {
        "text": text,
        "datetime": "2024-01-15 14:30:22",
        "start_xpoint": start,
        "end_xpoint": end,
    }


async def push_ereader_highlights(
    plugin_client: AsyncClient, highlights: list[dict[str, Any]]
) -> Response:
    return await plugin_client.post(
        "/api/v1/highlights/sync",
        json={"client_book_id": EREADER_CLIENT_BOOK_ID, "highlights": highlights},
    )


async def stored(db_session: AsyncSession, text: str) -> models.Highlight:
    db_session.expire_all()
    result = await db_session.execute(select(models.Highlight).filter_by(text=text))
    return result.scalar_one()


def refusal_events(logs: list[MutableMapping[str, Any]]) -> list[str]:
    """The events logged for each Refusal, in the order logged."""
    return [entry["event"] for entry in logs if entry["event"].startswith("refusing_")]


def refusals_of_page_views(logs: list[MutableMapping[str, Any]]) -> list[str]:
    """The reason logged for each refused Page View, in the order refused."""
    return [entry["reason"] for entry in logs if entry["event"] == "refusing_page_view"]


def page_view(
    start_xpoint: str,
    end_xpoint: str,
    shown_at: str = "10:05:00",
    duration_seconds: int = MINIMUM_READING_TIME_SECONDS,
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


async def push_ereader_sessions(
    plugin_client: AsyncClient, sessions: list[dict[str, Any]]
) -> Response:
    return await plugin_client.post(
        "/api/v1/reading_sessions/sync",
        json={"client_book_id": EREADER_CLIENT_BOOK_ID, "sessions": sessions},
    )


async def stored_session(db_session: AsyncSession, device_id: str) -> models.ReadingSession:
    db_session.expire_all()
    result = await db_session.execute(select(models.ReadingSession).filter_by(device_id=device_id))
    return result.scalar_one()


@pytest.mark.usefixtures("broken_locators")
async def test_a_highlight_push_succeeds_while_locator_derivation_is_broken(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await push_ereader_highlights(
        plugin_client,
        [
            highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
            highlight(ACROSS_DOCUMENTS_TEXT, CH1_P4, CH2_P1_END),
        ],
    )

    assert response.status_code == 200, response.text
    assert response.json()["highlights_created"] == 2
    assert offsets(await stored(db_session, ACROSS_DOCUMENTS_TEXT)) == at(136, 225)


@pytest.mark.usefixtures("broken_locators")
async def test_a_reading_session_push_succeeds_while_locator_derivation_is_broken(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await push_ereader_sessions(
        plugin_client,
        [reading_session("kobo-1"), reading_session("kobo-2", page_view(SESSION_END, CH2_P1_END))],
    )

    assert response.status_code == 200, response.text
    assert response.json()["created_count"] == 2
    assert (await stored_session(db_session, "kobo-2")).stop_offset == CharacterOffset(193)


async def test_a_reading_session_whose_page_views_the_epub_cannot_place_is_refused_beside_one_that_is(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    storage_dir: Path,
) -> None:
    await upload_epub(plugin_client)

    response = await push_ereader_sessions(
        plugin_client,
        [
            reading_session("kobo-1"),
            reading_session("kobo-2", page_view(UNPLACEABLE_START, UNPLACEABLE_END)),
        ],
    )

    assert response.status_code == 200, response.text
    assert (response.json()["created_count"], response.json()["refused_count"]) == (1, 1)
    devices = (await db_session.scalars(select(models.ReadingSession.device_id))).all()
    assert devices == ["kobo-1"]
