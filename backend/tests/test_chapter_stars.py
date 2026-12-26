"""Starring a chapter and taking its Star away."""

from fastapi import status
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from tests.conftest import create_test_chapter, plant_highlight
from tests.readium_helpers import another_users_book


def url(chapter_id: int) -> str:
    return f"/api/v1/chapters/{chapter_id}/star"


async def starred_on_the_book_page(client: AsyncClient, book_id: int) -> dict[str, bool]:
    """Whether each chapter on the book page is starred, by its name."""
    response = await client.get(f"/api/v1/books/{book_id}")
    assert response.status_code == status.HTTP_200_OK
    return {chapter["name"]: chapter["starred"] for chapter in response.json()["chapters"]}


async def test_starring_a_part_leaves_its_sub_chapters_and_highlights_unstarred(
    client: AsyncClient, db_session: AsyncSession, test_book: models.Book
) -> None:
    part = await create_test_chapter(db_session, test_book, name="Part One")
    await create_test_chapter(db_session, test_book, name="Attention", parent_id=part.id)
    highlight = await plant_highlight(db_session, test_book, "A passage", chapter_id=part.id)

    response = await client.put(url(part.id))

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert await starred_on_the_book_page(client, test_book.id) == {
        "Part One": True,
        "Attention": False,
    }
    await db_session.refresh(highlight)
    assert highlight.starred_at is None


async def test_starring_again_keeps_the_time_it_was_starred(
    client: AsyncClient, db_session: AsyncSession, test_chapter: models.Chapter
) -> None:
    await client.put(url(test_chapter.id))
    await db_session.refresh(test_chapter)
    starred_at = test_chapter.starred_at

    response = await client.put(url(test_chapter.id))

    assert response.status_code == status.HTTP_204_NO_CONTENT
    await db_session.refresh(test_chapter)
    assert starred_at is not None
    assert test_chapter.starred_at == starred_at


async def test_unstarring_can_be_repeated(
    client: AsyncClient, db_session: AsyncSession, test_book: models.Book
) -> None:
    first = await create_test_chapter(db_session, test_book, name="First")
    second = await create_test_chapter(db_session, test_book, name="Second")
    await client.put(url(first.id))
    await client.put(url(second.id))

    responses = [await client.delete(url(first.id)) for _ in range(2)]

    assert [r.status_code for r in responses] == [status.HTTP_204_NO_CONTENT] * 2
    assert await starred_on_the_book_page(client, test_book.id) == {"First": False, "Second": True}


async def test_another_users_chapter_is_not_found_and_stays_as_it_is(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    their_book = await another_users_book(db_session)
    theirs = await create_test_chapter(db_session, their_book, name="Theirs")

    response = await client.put(url(theirs.id))

    assert response.status_code == status.HTTP_404_NOT_FOUND
    await db_session.refresh(theirs)
    assert theirs.starred_at is None
