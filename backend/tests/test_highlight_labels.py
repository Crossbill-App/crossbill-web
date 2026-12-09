"""A label is the name a reader gave a colour, in one book or everywhere.

A highlight's label is its book's label for its colour, else the reader's global
label for that colour.
"""

from datetime import datetime
from typing import Any

import pytest
from fastapi import status
from httpx import AsyncClient
from sqlalchemy import select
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
NEUTRAL = "#6B7280"

NINE_COLOURS = ["yellow", "orange", "red", "purple", "blue", "cyan", "green", "olive", "gray"]


async def a_book(db_session: AsyncSession, title: str = "Labelled") -> models.Book:
    return await create_test_book(
        db_session=db_session, user_id=DEFAULT_USER_ID, title=title, author="A"
    )


async def a_highlight(
    db_session: AsyncSession,
    book: models.Book,
    text: str,
    color: str,
    chapter_id: int | None = None,
    deleted_at: datetime | None = None,
) -> models.Highlight:
    return await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=book.user_id,
        text=text,
        datetime_str="2024-01-15 14:00:00",
        color=color,
        chapter_id=chapter_id,
        deleted_at=deleted_at,
    )


async def book_labels(client: AsyncClient, book: models.Book) -> list[dict[str, Any]]:
    response = await client.get(f"/api/v1/books/{book.id}/highlight-labels")
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()["items"]


async def global_labels(client: AsyncClient) -> dict[str, str | None]:
    response = await client.get("/api/v1/highlight-labels")
    assert response.status_code == status.HTTP_200_OK, response.text
    return {item["color"]: item["label"] for item in response.json()["items"]}


async def shown_labels(client: AsyncClient, book: models.Book) -> dict[int, dict[str, Any]]:
    """The label each of the book's highlights wears on the book page, by highlight id."""
    response = await client.get(f"/api/v1/books/{book.id}")
    assert response.status_code == status.HTTP_200_OK, response.text
    return {
        highlight["id"]: highlight["label"]
        for chapter in response.json()["chapters"]
        for highlight in chapter["highlights"]
    }


async def test_a_books_listing_is_the_colours_its_live_highlights_are_drawn_in(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book = await a_book(db_session)
    await a_highlight(db_session, book, "First yellow", "yellow")
    await a_highlight(db_session, book, "Second yellow", "yellow")
    await a_highlight(db_session, book, "One red", "red")
    await a_highlight(db_session, book, "A deleted blue", "blue", deleted_at=book.created_at)
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, book.id, "yellow", "Key idea")
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, None, "yellow", "Important")
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, None, "red", "Disagree")
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, book.id, "green", "Unused")

    assert await book_labels(client, book) == [
        {
            "color": "yellow",
            "display_color": YELLOW,
            "label": "Key idea",
            "global_label": "Important",
            "highlight_count": 2,
        },
        {
            "color": "red",
            "display_color": RED,
            "label": None,
            "global_label": "Disagree",
            "highlight_count": 1,
        },
    ]


async def test_a_colour_outside_the_nine_is_listed_in_the_neutral_colour(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book = await a_book(db_session)
    await a_highlight(db_session, book, "From a newer e-reader", "magenta")

    assert await book_labels(client, book) == [
        {
            "color": "magenta",
            "display_color": NEUTRAL,
            "label": None,
            "global_label": None,
            "highlight_count": 1,
        }
    ]


async def test_another_books_labels_and_highlights_stay_out_of_the_listing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book = await a_book(db_session)
    elsewhere = await a_book(db_session, "Elsewhere")
    await a_highlight(db_session, book, "Here", "yellow")
    await a_highlight(db_session, elsewhere, "There", "yellow")
    await a_highlight(db_session, elsewhere, "There too", "red")
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, elsewhere.id, "yellow", "Theirs")

    [yellow] = await book_labels(client, book)

    assert (yellow["label"], yellow["highlight_count"]) == (None, 1)


async def test_a_book_label_overrides_the_global_one_and_clearing_it_restores_the_global(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book = await a_book(db_session)
    chapter = await create_test_chapter(db_session, book, name="One", chapter_number=1)
    highlight = await a_highlight(db_session, book, "A passage", "yellow", chapter_id=chapter.id)

    response = await client.put("/api/v1/highlight-labels/yellow", json={"label": "Important"})
    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json() == {"color": "yellow", "label": "Important"}
    assert (await shown_labels(client, book))[highlight.id] == {
        "color": "yellow",
        "text": "Important",
        "display_color": YELLOW,
    }

    response = await client.put(
        f"/api/v1/books/{book.id}/highlight-labels/yellow", json={"label": "  Key idea "}
    )
    assert response.status_code == status.HTTP_200_OK, response.text
    assert response.json() == {"color": "yellow", "label": "Key idea"}
    assert (await shown_labels(client, book))[highlight.id]["text"] == "Key idea"

    response = await client.delete(f"/api/v1/books/{book.id}/highlight-labels/yellow")
    assert response.status_code == status.HTTP_204_NO_CONTENT, response.text
    assert (await shown_labels(client, book))[highlight.id]["text"] == "Important"
    [listed] = await book_labels(client, book)
    assert (listed["label"], listed["global_label"]) == (None, "Important")


async def test_a_book_label_names_that_colour_in_that_book_only(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book = await a_book(db_session)
    elsewhere = await a_book(db_session, "Elsewhere")
    chapter = await create_test_chapter(db_session, elsewhere, name="One", chapter_number=1)
    there = await a_highlight(db_session, elsewhere, "There", "yellow", chapter_id=chapter.id)
    await a_highlight(db_session, book, "Here, in red", "red")

    await client.put(f"/api/v1/books/{book.id}/highlight-labels/yellow", json={"label": "Key idea"})

    assert (await shown_labels(client, elsewhere))[there.id]["text"] is None
    assert [item["label"] for item in await book_labels(client, book)] == [None]


async def test_setting_a_label_again_renames_it(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book = await a_book(db_session)
    await a_highlight(db_session, book, "A passage", "yellow")
    url = f"/api/v1/books/{book.id}/highlight-labels/yellow"

    await client.put(url, json={"label": "First"})
    response = await client.put(url, json={"label": "Second"})

    assert response.status_code == status.HTTP_200_OK, response.text
    assert [item["label"] for item in await book_labels(client, book)] == ["Second"]
    await client.put("/api/v1/highlight-labels/yellow", json={"label": "One"})
    await client.put("/api/v1/highlight-labels/yellow", json={"label": "Two"})
    assert (await global_labels(client))["yellow"] == "Two"


async def test_the_global_listing_is_the_nine_colours_with_the_names_given_so_far(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    book = await a_book(db_session)
    await create_test_highlight_label(db_session, DEFAULT_USER_ID, book.id, "red", "Book only")
    await client.put("/api/v1/highlight-labels/green", json={"label": "Agree"})

    response = await client.get("/api/v1/highlight-labels")

    items = response.json()["items"]
    assert [item["color"] for item in items] == NINE_COLOURS
    assert items[0] == {"color": "yellow", "display_color": YELLOW, "label": None}
    assert await global_labels(client) == dict.fromkeys(NINE_COLOURS) | {"green": "Agree"}


async def test_clearing_a_global_label_leaves_the_colour_unnamed(client: AsyncClient) -> None:
    await client.put("/api/v1/highlight-labels/green", json={"label": "Agree"})

    response = await client.delete("/api/v1/highlight-labels/green")

    assert response.status_code == status.HTTP_204_NO_CONTENT, response.text
    assert (await global_labels(client))["green"] is None


@pytest.mark.parametrize("scope", ["book", "global"])
async def test_a_colour_outside_the_nine_cannot_be_labelled(
    client: AsyncClient, db_session: AsyncSession, scope: str
) -> None:
    book = await a_book(db_session)
    prefix = f"/api/v1/books/{book.id}" if scope == "book" else "/api/v1"

    response = await client.put(f"{prefix}/highlight-labels/magenta", json={"label": "Nope"})

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    stored = (await db_session.execute(select(models.HighlightLabel))).scalars().all()
    assert stored == []


@pytest.mark.parametrize("label", ["", "   ", "x" * 256])
async def test_a_label_needs_a_name_that_fits(client: AsyncClient, label: str) -> None:
    response = await client.put("/api/v1/highlight-labels/yellow", json={"label": label})

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert (await global_labels(client))["yellow"] is None


async def test_another_readers_book_has_no_labels_to_read_set_or_clear(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    theirs = await another_users_book(db_session)
    await a_highlight(db_session, theirs, "Not yours", "yellow")
    await create_test_highlight_label(db_session, theirs.user_id, theirs.id, "yellow", "Theirs")
    url = f"/api/v1/books/{theirs.id}/highlight-labels"

    assert (await client.get(url)).status_code == status.HTTP_404_NOT_FOUND
    assert (
        await client.put(f"{url}/yellow", json={"label": "Mine now"})
    ).status_code == status.HTTP_404_NOT_FOUND
    assert (await client.delete(f"{url}/yellow")).status_code == status.HTTP_404_NOT_FOUND

    stored = (await db_session.execute(select(models.HighlightLabel))).scalars().all()
    assert [(row.user_id, row.label) for row in stored] == [(theirs.user_id, "Theirs")]


async def test_another_readers_global_labels_are_theirs_alone(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    theirs = await another_users_book(db_session)
    await create_test_highlight_label(db_session, theirs.user_id, None, "yellow", "Theirs")
    book = await a_book(db_session)
    chapter = await create_test_chapter(db_session, book, name="One", chapter_number=1)
    highlight = await a_highlight(db_session, book, "Mine", "yellow", chapter_id=chapter.id)

    assert (await global_labels(client))["yellow"] is None
    assert (await shown_labels(client, book))[highlight.id]["text"] is None

    await client.put("/api/v1/highlight-labels/yellow", json={"label": "Mine"})
    await client.delete("/api/v1/highlight-labels/yellow")

    stored = (await db_session.execute(select(models.HighlightLabel))).scalars().all()
    assert [(row.user_id, row.label) for row in stored] == [(theirs.user_id, "Theirs")]
