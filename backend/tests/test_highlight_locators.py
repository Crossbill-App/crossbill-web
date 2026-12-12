"""The highlight-locator routes -- a book's whole list and one highlight (R4.3, #829).

Each Locator is derived from the highlight's xpoints against the book's EPUB,
``minimal.epub``, when the route is read. The xpoints are the ones the sync tests
place in it.
"""

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from tests.conftest import create_test_highlight
from tests.fakes import ObservedReadiumBookLocations
from tests.readium_helpers import assert_another_users_book_is_not_found, hold_publication_cookie
from tests.test_locator_ingest import (
    ACROSS_DOCUMENTS_TEXT,
    CH1_P4,
    CH2_P1_END,
    PLACEABLE_END,
    PLACEABLE_SELECTOR,
    PLACEABLE_START,
    PLACEABLE_TEXT,
    SESSION_END,
    SESSION_END_SELECTOR,
)

SECOND_QUOTE = "Morning arrived without ceremony"


def url(book_id: int) -> str:
    return f"/api/v1/books/{book_id}/highlight-locators"


def highlight_url(highlight_id: int) -> str:
    return f"/api/v1/highlights/{highlight_id}/locator"


async def add_highlight(
    db_session: AsyncSession,
    book: models.Book,
    user_id: int,
    text: str = PLACEABLE_TEXT,
    xpoints: tuple[str, str] = (PLACEABLE_START, PLACEABLE_END),
    deleted: bool = False,
) -> models.Highlight:
    start, end = xpoints
    return await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=user_id,
        text=text,
        datetime_str="2024-01-15 14:30:22",
        start_xpoint=start,
        end_xpoint=end,
        deleted_at=datetime.now(UTC) if deleted else None,
    )


async def add_second(db_session: AsyncSession, book: models.Book, user_id: int) -> models.Highlight:
    return await add_highlight(db_session, book, user_id, SECOND_QUOTE, (SESSION_END, CH2_P1_END))


async def items(client: AsyncClient, book: models.Book) -> list[dict[str, Any]]:
    response = await client.get(url(book.id))
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()["items"]


async def answer_for(client: AsyncClient, highlight: models.Highlight) -> dict[str, Any]:
    response = await client.get(highlight_url(highlight.id))
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def test_each_locator_is_derived_from_the_xpoints_in_the_coordinates_the_manifest_publishes(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    first = await add_highlight(db_session, readable_book, test_user.id)
    second = await add_second(db_session, readable_book, test_user.id)

    served = await items(client, readable_book)

    assert [item["highlight_id"] for item in served] == [first.id, second.id]
    assert served[0]["locator"]["href"] == "resources/OEBPS/chapter1.xhtml"
    assert served[0]["locator"]["type"] == "application/xhtml+xml"
    assert served[0]["locator"]["locations"]["cssSelector"] == PLACEABLE_SELECTOR
    assert 0.0 < served[0]["locator"]["locations"]["progression"] < 1.0
    assert served[0]["locator"]["text"]["highlight"] == PLACEABLE_TEXT
    assert served[1]["locator"]["href"] == "resources/OEBPS/chapter2.xhtml"
    assert served[1]["locator"]["locations"]["cssSelector"] == SESSION_END_SELECTOR
    assert served[1]["locator"]["text"]["highlight"] == SECOND_QUOTE


async def test_a_book_is_parsed_once_for_all_of_its_highlights(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
    observed_book_locations: ObservedReadiumBookLocations,
) -> None:
    await add_highlight(db_session, readable_book, test_user.id)
    await add_second(db_session, readable_book, test_user.id)

    await items(client, readable_book)

    assert (observed_book_locations.opens, observed_book_locations.locator_calls) == (1, 2)


async def test_a_highlight_whose_ends_lie_in_two_spine_documents_is_served_without_a_locator(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    placed = await add_highlight(db_session, readable_book, test_user.id)
    across = await add_highlight(
        db_session, readable_book, test_user.id, ACROSS_DOCUMENTS_TEXT, (CH1_P4, CH2_P1_END)
    )

    served = await items(client, readable_book)

    assert [("locator" in item, item["highlight_id"]) for item in served] == [
        (True, placed.id),
        (False, across.id),
    ]
    assert await answer_for(client, across) == {"highlight_id": across.id}


async def test_a_derivation_that_raises_fails_the_read(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
    broken_locators: ObservedReadiumBookLocations,
) -> None:
    highlight = await add_highlight(db_session, readable_book, test_user.id)

    with pytest.raises(RuntimeError, match="the locators broke"):
        await client.get(url(readable_book.id))
    with pytest.raises(RuntimeError, match="the locators broke"):
        await client.get(highlight_url(highlight.id))


async def test_a_deleted_highlight_is_absent_while_its_live_sibling_is_listed(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await add_highlight(db_session, readable_book, test_user.id, deleted=True)
    live = await add_second(db_session, readable_book, test_user.id)

    served = await items(client, readable_book)

    assert [item["highlight_id"] for item in served] == [live.id]


async def test_a_book_with_no_highlights_answers_an_empty_list_without_parsing_it(
    client: AsyncClient,
    readable_book: models.Book,
    observed_book_locations: ObservedReadiumBookLocations,
) -> None:
    assert await items(client, readable_book) == []
    assert observed_book_locations.opens == 0


async def test_another_users_highlight_on_this_book_is_not_listed(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    """A highlight carries its own user, and the book id alone would reach this one."""
    stranger = models.User(email="stranger-locators@test.com", hashed_password="x")
    db_session.add(stranger)
    await db_session.commit()
    await add_highlight(db_session, readable_book, stranger.id)
    mine = await add_second(db_session, readable_book, test_user.id)

    served = await items(client, readable_book)

    assert [item["highlight_id"] for item in served] == [mine.id]


async def test_another_users_book_is_not_found(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await assert_another_users_book_is_not_found(client, db_session, url)


async def test_the_publication_cookie_is_not_a_key_to_this_route(
    browser_client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    test_book: models.Book,
) -> None:
    # The cookie is planted under the whole API and under the host httpx's jar
    # actually stores, so what is under test is the refusal rather than the
    # browser never offering it.
    await hold_publication_cookie(browser_client, db_session, test_user.id, test_book)

    response = await browser_client.get(url(test_book.id))

    assert response.status_code == status.HTTP_401_UNAUTHORIZED, response.text


async def test_one_highlights_locator_is_derived_in_the_coordinates_the_manifest_publishes(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await add_highlight(db_session, readable_book, test_user.id)
    highlight = await add_second(db_session, readable_book, test_user.id)

    answer = await answer_for(client, highlight)

    assert answer["highlight_id"] == highlight.id
    assert answer["locator"]["href"] == "resources/OEBPS/chapter2.xhtml"
    assert answer["locator"]["type"] == "application/xhtml+xml"
    assert answer["locator"]["locations"]["cssSelector"] == SESSION_END_SELECTOR
    assert 0.0 <= answer["locator"]["locations"]["progression"] < 1.0
    assert answer["locator"]["text"]["highlight"] == SECOND_QUOTE


async def test_a_deleted_highlight_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    highlight = await add_highlight(db_session, readable_book, test_user.id, deleted=True)

    response = await client.get(highlight_url(highlight.id))

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    assert response.json()["error"] == "not_found"


async def test_another_users_highlight_on_this_book_is_not_found(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
) -> None:
    """A highlight carries its own user, and the id alone would reach this one."""
    stranger = models.User(email="stranger-one-locator@test.com", hashed_password="x")
    db_session.add(stranger)
    await db_session.commit()
    theirs = await add_highlight(db_session, readable_book, stranger.id)

    response = await client.get(highlight_url(theirs.id))

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    assert response.json()["error"] == "not_found"


async def test_the_publication_cookie_is_not_a_key_to_one_highlights_locator(
    browser_client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    test_book: models.Book,
) -> None:
    await hold_publication_cookie(browser_client, db_session, test_user.id, test_book)
    highlight = await add_highlight(db_session, test_book, test_user.id)

    response = await browser_client.get(highlight_url(highlight.id))

    assert response.status_code == status.HTTP_401_UNAUTHORIZED, response.text
