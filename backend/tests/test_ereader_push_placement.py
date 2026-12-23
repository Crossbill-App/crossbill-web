"""The two e-reader Pushes place what they store against the book's EPUB, and derive
no Readium Locator: the Web Reader derives one when it reads.

The book is ``minimal.epub``.
"""

from pathlib import Path

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects import CharacterOffset
from tests.conftest import upload_epub
from tests.minimal_epub import (
    ACROSS_DOCUMENTS_TEXT,
    CH1_P4,
    CH2_P1,
    CH2_P1_END,
    PLACEABLE_END,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    UNPLACEABLE_END,
    UNPLACEABLE_START,
)
from tests.push_helpers import (
    at,
    highlight,
    offsets,
    page_view,
    push_ereader_highlights,
    push_ereader_sessions,
    reading_session,
    stored,
    stored_session,
)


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
        [reading_session("kobo-1"), reading_session("kobo-2", page_view(CH2_P1, CH2_P1_END))],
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
