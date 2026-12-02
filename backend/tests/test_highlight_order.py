"""Every listing of a book's highlights shows them in one order: where they sit in the book."""

from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import CharacterOffset, CharacterRange
from src.models import Book, Chapter, Highlight, User
from tests.conftest import (
    create_test_book,
    create_test_chapter,
    create_test_highlight,
    create_test_reading_session,
)

IN_BOOK_ORDER = ["First passage", "Second passage", "Third passage", "Fourth passage"]


def chars(start: int, end: int) -> CharacterRange:
    return CharacterRange(start=CharacterOffset(start), end=CharacterOffset(end))


@pytest.fixture
async def book(db_session: AsyncSession, test_user: User) -> Book:
    return await create_test_book(
        db_session, test_user.id, title="Ordered Book", client_book_id="ordered"
    )


@pytest.fixture
async def chapter(db_session: AsyncSession, book: Book) -> Chapter:
    return await create_test_chapter(db_session, book, "Only chapter", chapter_number=1)


@pytest.fixture
async def highlights(db_session: AsyncSession, book: Book, chapter: Chapter) -> list[Highlight]:
    """Created, and paged, in an order unlike their place in the book.

    The second has no page, as a Web Reader highlight has none, and shares its
    start with the first; the fourth shares both offsets with the third.
    """
    placed = [
        ("Third passage", 1, chars(300, 310)),
        ("Second passage", None, chars(100, 150)),
        ("First passage", 3, chars(100, 110)),
        ("Fourth passage", 2, chars(300, 310)),
    ]
    return [
        await create_test_highlight(
            db_session,
            book,
            book.user_id,
            text=text,
            datetime_str="2024-01-15 14:30:22",
            page=page,
            chapter_id=chapter.id,
            offsets=offsets,
        )
        for text, page, offsets in placed
    ]


async def test_book_details_lists_a_chapters_highlights_in_book_order(
    client: AsyncClient, book: Book, highlights: list[Highlight]
) -> None:
    response = await client.get(f"/api/v1/books/{book.id}")

    assert response.status_code == 200, response.text
    (chapter,) = response.json()["chapters"]
    assert [h["text"] for h in chapter["highlights"]] == IN_BOOK_ORDER


async def test_a_highlight_whose_offsets_are_not_counted_yet_is_listed_last(
    client: AsyncClient,
    db_session: AsyncSession,
    book: Book,
    chapter: Chapter,
    highlights: list[Highlight],
) -> None:
    await create_test_highlight(
        db_session,
        book,
        book.user_id,
        text="Uncounted passage",
        datetime_str="2024-01-15 14:30:22",
        chapter_id=chapter.id,
    )

    response = await client.get(f"/api/v1/books/{book.id}")

    assert response.status_code == 200, response.text
    (listed,) = response.json()["chapters"]
    assert [h["text"] for h in listed["highlights"]] == [*IN_BOOK_ORDER, "Uncounted passage"]


async def test_highlight_search_lists_each_chapters_matches_in_book_order(
    client: AsyncClient, book: Book, highlights: list[Highlight]
) -> None:
    response = await client.get(
        f"/api/v1/books/{book.id}/highlights", params={"searchText": "passage"}
    )

    assert response.status_code == 200, response.text
    (chapter,) = response.json()["chapters"]
    assert [h["text"] for h in chapter["highlights"]] == IN_BOOK_ORDER


async def test_a_reading_session_lists_its_highlights_in_book_order(
    client: AsyncClient, db_session: AsyncSession, book: Book, highlights: list[Highlight]
) -> None:
    session = await create_test_reading_session(
        db_session, book, book.user_id, datetime(2024, 1, 15, tzinfo=UTC) - timedelta(hours=1)
    )
    session.highlights.extend(highlights)
    await db_session.commit()

    response = await client.get(f"/api/v1/books/{book.id}/reading_sessions")

    assert response.status_code == 200, response.text
    (listed,) = response.json()["items"]
    assert [h["text"] for h in listed["highlights"]] == IN_BOOK_ORDER


async def test_the_ereader_pull_lists_highlights_in_book_order(
    plugin_client: AsyncClient, highlights: list[Highlight]
) -> None:
    response = await plugin_client.get("/api/v1/ereader/books/ordered/highlights")

    assert response.status_code == 200, response.text
    assert [h["text"] for h in response.json()["items"]] == IN_BOOK_ORDER
