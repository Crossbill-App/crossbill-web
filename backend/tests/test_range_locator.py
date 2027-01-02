"""The range-locator read -- where the Web Reader opens a range given as two xpoints.

The Locator is derived from the xpoints against the book's EPUB, ``minimal.epub``.
"""

from typing import Any
from urllib.parse import urlencode

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from tests.minimal_epub import (
    CH1_P4,
    CH1_P4_SELECTOR,
    CH2_P1_END,
    PLACEABLE_END,
    PLACEABLE_SELECTOR,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    UNPLACEABLE_END,
    UNPLACEABLE_START,
)
from tests.readium_helpers import (
    assert_another_users_book_is_not_found,
    assert_not_found,
    assert_the_publication_cookie_is_refused,
)

CH1_HREF = "resources/OEBPS/chapter1.xhtml"


def url(book_id: int, start: str = PLACEABLE_START, end: str = PLACEABLE_END) -> str:
    query = urlencode({"start_xpoint": start, "end_xpoint": end})
    return f"/api/v1/readium/books/{book_id}/range-locator?{query}"


async def answer_for(
    client: AsyncClient, book: models.Book, start: str, end: str
) -> dict[str, Any]:
    response = await client.get(url(book.id, start, end))
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def test_a_range_is_answered_with_the_locator_quoting_it(
    client: AsyncClient, readable_book: models.Book
) -> None:
    answer = await answer_for(client, readable_book, PLACEABLE_START, PLACEABLE_END)

    assert answer["extent"] == "range"
    assert answer["locator"]["href"] == CH1_HREF
    assert answer["locator"]["type"] == "application/xhtml+xml"
    assert answer["locator"]["locations"]["cssSelector"] == PLACEABLE_SELECTOR
    assert 0.0 < answer["locator"]["locations"]["progression"] < 1.0
    assert answer["locator"]["text"]["highlight"] == PLACEABLE_TEXT


@pytest.mark.parametrize("end", [CH2_P1_END, UNPLACEABLE_END, PLACEABLE_START])
async def test_a_range_with_no_single_locator_is_answered_with_the_locator_of_its_start(
    client: AsyncClient, readable_book: models.Book, end: str
) -> None:
    """Its end lies in another document, names no place, or comes before its start."""
    answer = await answer_for(client, readable_book, CH1_P4, end)

    assert answer["extent"] == "start"
    assert answer["locator"]["href"] == CH1_HREF
    assert answer["locator"]["locations"]["cssSelector"] == CH1_P4_SELECTOR
    assert answer["locator"]["text"]["highlight"] == ""
    assert answer["locator"]["text"]["after"].startswith("Nothing else in the house moved")


@pytest.mark.parametrize(
    "start", [UNPLACEABLE_START, "not an xpoint", ""], ids=["absent", "malformed", "empty"]
)
async def test_a_start_that_names_no_place_in_the_book_is_not_found(
    client: AsyncClient, readable_book: models.Book, start: str
) -> None:
    assert_not_found(await client.get(url(readable_book.id, start, UNPLACEABLE_END)))


async def test_a_book_that_does_not_exist_is_not_found(client: AsyncClient) -> None:
    assert_not_found(await client.get(url(99999)))


async def test_another_users_book_is_not_found(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await assert_another_users_book_is_not_found(client, db_session, url)


async def test_the_publication_cookie_is_not_a_key_to_this_route(
    browser_client: AsyncClient, db_session: AsyncSession, test_book: models.Book
) -> None:
    await assert_the_publication_cookie_is_refused(
        browser_client, db_session, test_book, url(test_book.id)
    )
