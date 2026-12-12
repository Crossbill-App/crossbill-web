"""Recolouring one highlight without repainting its neighbours.

The colour a passage is drawn in is the highlight's own, so
``PATCH .../highlights/{id}/color`` changes that one highlight, and its label
follows from the colour.
"""

from typing import Any, TypedDict, Unpack

from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from tests.conftest import (
    create_test_book,
    create_test_chapter,
    create_test_highlight,
    create_test_highlight_label,
)
from tests.readium_helpers import another_users_book

DEFAULT_USER_ID = 1

YELLOW = "#F59E0B"
RED = "#EF4444"


def url(book_id: int, highlight_id: int) -> str:
    return f"/api/v1/books/{book_id}/highlights/{highlight_id}/color"


class Colour(TypedDict, total=False):
    device_color: str
    device_style: str


async def recolour(
    client: AsyncClient,
    book: models.Book,
    highlight: models.Highlight,
    **body: Unpack[Colour],
) -> Response:
    return await client.patch(url(book.id, highlight.id), json=body)


async def a_book_of_two_yellow_highlights(
    db_session: AsyncSession,
) -> tuple[models.Book, models.Highlight, models.Highlight]:
    """Two passages marked with the same highlighter."""
    book = await create_test_book(
        db_session=db_session, user_id=DEFAULT_USER_ID, title="Two Yellows", author="A"
    )
    chapter = await create_test_chapter(db_session, book, name="One", chapter_number=1)
    first, second = [
        await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=DEFAULT_USER_ID,
            text=text,
            datetime_str="2024-01-15 14:00:00",
            chapter_id=chapter.id,
            color="yellow",
            drawing_style="underscore",
        )
        for text in ("The lantern went out", "Morning arrived without ceremony")
    ]
    return book, first, second


async def drawn_highlights(client: AsyncClient, book: models.Book) -> dict[int, dict[str, Any]]:
    """The label of every highlight of the book as the reader draws it, by id."""
    response = await client.get(f"/api/v1/books/{book.id}")
    assert response.status_code == status.HTTP_200_OK, response.text
    return {
        highlight["id"]: highlight["label"]
        for chapter in response.json()["chapters"]
        for highlight in chapter["highlights"]
    }


async def test_recolouring_one_highlight_leaves_its_neighbour_in_its_own_colour(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book, first, second = await a_book_of_two_yellow_highlights(db_session)

    response = await recolour(client, book, second, device_color="red")

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json() == {"color": "red", "text": None, "display_color": RED}

    drawn = await drawn_highlights(client, book)
    assert drawn[second.id] == {"color": "red", "text": None, "display_color": RED}
    assert drawn[first.id] == {"color": "yellow", "text": None, "display_color": YELLOW}


async def test_a_recolouring_outlasts_the_request(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    """The app shares the test's session, so a rollback discards what it left uncommitted."""
    book, first, _ = await a_book_of_two_yellow_highlights(db_session)

    await recolour(client, book, first, device_color="red")
    await db_session.rollback()

    await db_session.refresh(first)
    assert first.color == "red"


async def test_a_recoloured_highlight_keeps_its_drawing_style_unless_one_is_sent(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book, first, second = await a_book_of_two_yellow_highlights(db_session)

    await recolour(client, book, first, device_color="red")
    await recolour(client, book, second, device_color="red", device_style="strikeout")

    await db_session.refresh(first)
    await db_session.refresh(second)
    assert (first.color, first.drawing_style) == ("red", "underscore")
    assert (second.color, second.drawing_style) == ("red", "strikeout")


async def test_a_highlight_moved_to_a_labelled_colour_wears_that_label(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book, first, second = await a_book_of_two_yellow_highlights(db_session)
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, book.id, "yellow", "Key idea")
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, book.id, "red", "Disagree")

    body = (await recolour(client, book, second, device_color="red")).json()

    assert body["text"] == "Disagree"
    drawn = await drawn_highlights(client, book)
    assert (drawn[first.id]["text"], drawn[second.id]["text"]) == ("Key idea", "Disagree")


async def test_the_colour_a_highlight_already_wears_is_no_error(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book, _, second = await a_book_of_two_yellow_highlights(db_session)

    response = await recolour(client, book, second, device_color="yellow")

    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json()["color"] == "yellow"


async def test_a_colour_outside_the_nine_is_refused(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book, _, second = await a_book_of_two_yellow_highlights(db_session)

    for colour in ("  ", "magenta"):
        response = await recolour(client, book, second, device_color=colour)
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text

    assert (await drawn_highlights(client, book))[second.id]["color"] == "yellow"


async def test_a_highlight_of_another_book_is_not_this_books_to_recolour(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book, _, second = await a_book_of_two_yellow_highlights(db_session)
    elsewhere = await create_test_book(
        db_session=db_session, user_id=DEFAULT_USER_ID, title="Elsewhere", author="A"
    )

    response = await recolour(client, elsewhere, second, device_color="red")

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    assert (await drawn_highlights(client, book))[second.id]["color"] == "yellow"


async def test_another_readers_highlight_is_not_ours_to_recolour(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    theirs = await another_users_book(db_session)
    their_highlight = await create_test_highlight(
        db_session=db_session,
        book=theirs,
        user_id=theirs.user_id,
        text="Not yours to recolour",
        datetime_str="2024-01-15 14:00:00",
        color="yellow",
    )

    response = await recolour(client, theirs, their_highlight, device_color="red")

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    await db_session.refresh(their_highlight)
    assert their_highlight.color == "yellow"
