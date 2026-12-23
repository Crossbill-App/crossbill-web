"""The Character Offsets the e-reader Pushes store beside the xpoints they receive.

The book is ``minimal.epub``. Chapter one's text runs "Chapter One" (0-11), then
four paragraphs of 33, 59, 33 and 46 characters starting at 11, 44, 103 and 136;
chapter two's starts at 182 with "Chapter Two", its first paragraph at 193.
No response carries an offset, so every assertion reads the stored row.
"""

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from src.domain.common.value_objects import CharacterOffset
from tests.minimal_epub import (
    CH1_P1,
    CH1_P4,
    CH1_P4_END,
    PLACEABLE_END,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    UNPLACEABLE_END,
    UNPLACEABLE_START,
    UNPLACEABLE_TEXT,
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


async def test_a_pushed_highlight_stores_the_characters_it_spans(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    response = await push_ereader_highlights(
        plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)]
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    # Chapter one's third paragraph, 32 characters into it.
    assert offsets(await stored(db_session, PLACEABLE_TEXT)) == at(103, 135)


async def test_changing_a_highlights_colour_on_the_web_keeps_its_offsets(
    client: AsyncClient, plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    await push_ereader_highlights(
        plugin_client, [highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END)]
    )
    row = await stored(db_session, PLACEABLE_TEXT)

    response = await client.patch(
        f"/api/v1/books/{uploaded_book_id}/highlights/{row.id}/color", json={"color": "red"}
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    assert offsets(await stored(db_session, PLACEABLE_TEXT)) == at(103, 135)


@pytest.mark.parametrize(
    ("start", "end"),
    [(UNPLACEABLE_START, UNPLACEABLE_END), ("not an xpoint", PLACEABLE_END)],
    ids=["names-no-place", "malformed"],
)
async def test_a_highlight_whose_xpoints_name_no_place_in_the_book_is_refused(
    plugin_client: AsyncClient,
    db_session: AsyncSession,
    uploaded_book_id: int,
    start: str,
    end: str,
) -> None:
    """The rest of the Push is stored beside it, a malformed xpoint included."""
    response = await push_ereader_highlights(
        plugin_client,
        [
            highlight(UNPLACEABLE_TEXT, start, end),
            highlight(PLACEABLE_TEXT, PLACEABLE_START, PLACEABLE_END),
        ],
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    counts = response.json()
    assert (counts["highlights_created"], counts["highlights_refused"]) == (1, 1)
    stored_texts = (await db_session.scalars(select(models.Highlight.text))).all()
    assert stored_texts == [PLACEABLE_TEXT]


async def test_a_pushed_reading_session_stores_where_it_stopped_and_nothing_of_where_it_began(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    response = await push_ereader_sessions(
        plugin_client,
        [
            reading_session(
                "kobo-1",
                page_view(CH1_P1, PLACEABLE_END, shown_at="10:05:00"),
                page_view(CH1_P4, CH1_P4_END, shown_at="10:30:00"),
            )
        ],
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    row = await stored_session(db_session, "kobo-1")
    assert (row.stop_xpoint, row.stop_offset) == (CH1_P4, CharacterOffset(136))


async def test_a_reading_session_whose_last_page_view_the_book_lacks_stops_at_the_last_one_it_places(
    plugin_client: AsyncClient, db_session: AsyncSession, uploaded_book_id: int
) -> None:
    response = await push_ereader_sessions(
        plugin_client,
        [
            reading_session(
                "kobo-1",
                page_view(CH1_P1, PLACEABLE_END, shown_at="10:05:00"),
                page_view(UNPLACEABLE_START, UNPLACEABLE_END, shown_at="10:30:00"),
            )
        ],
    )

    assert response.status_code == status.HTTP_200_OK, response.text
    row = await stored_session(db_session, "kobo-1")
    assert (row.stop_xpoint, row.stop_offset) == (CH1_P1, CharacterOffset(11))
