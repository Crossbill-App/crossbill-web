"""Starring a highlight and taking its Star away."""

from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from tests.conftest import create_test_book, create_test_chapter, plant_highlight
from tests.readium_helpers import another_users_book

DEFAULT_USER_ID = 1


def url(book_id: int, highlight_id: int) -> str:
    return f"/api/v1/books/{book_id}/highlights/{highlight_id}/star"


async def star(client: AsyncClient, highlight: models.Highlight) -> Response:
    return await client.put(url(highlight.book_id, highlight.id))


async def starred_on_the_book_page(client: AsyncClient, book_id: int) -> dict[str, bool]:
    """Whether each highlight on the book page is starred, by its text."""
    response = await client.get(f"/api/v1/books/{book_id}")
    assert response.status_code == status.HTTP_200_OK
    return {
        highlight["text"]: highlight["starred"]
        for chapter in response.json()["chapters"]
        for highlight in chapter["highlights"]
    }


async def two_highlights(
    db_session: AsyncSession, book: models.Book
) -> tuple[models.Highlight, models.Highlight]:
    chapter = await create_test_chapter(db_session, book, name="One", chapter_number=1)
    return (
        await plant_highlight(db_session, book, "First", chapter_id=chapter.id),
        await plant_highlight(db_session, book, "Second", chapter_id=chapter.id),
    )


async def test_starring_a_highlight_stars_only_that_one(
    client: AsyncClient, db_session: AsyncSession, test_book: models.Book
) -> None:
    first, _ = await two_highlights(db_session, test_book)

    response = await star(client, first)

    assert response.status_code == status.HTTP_204_NO_CONTENT
    assert await starred_on_the_book_page(client, test_book.id) == {"First": True, "Second": False}


async def test_starring_again_keeps_the_time_it_was_starred(
    client: AsyncClient, db_session: AsyncSession, test_highlight: models.Highlight
) -> None:
    await star(client, test_highlight)
    await db_session.refresh(test_highlight)
    starred_at = test_highlight.starred_at

    response = await star(client, test_highlight)

    assert response.status_code == status.HTTP_204_NO_CONTENT
    await db_session.refresh(test_highlight)
    assert starred_at is not None
    assert test_highlight.starred_at == starred_at


async def test_unstarring_can_be_repeated(
    client: AsyncClient, db_session: AsyncSession, test_book: models.Book
) -> None:
    first, second = await two_highlights(db_session, test_book)
    await star(client, first)
    await star(client, second)

    responses = [await client.delete(url(test_book.id, first.id)) for _ in range(2)]

    assert [r.status_code for r in responses] == [status.HTTP_204_NO_CONTENT] * 2
    assert await starred_on_the_book_page(client, test_book.id) == {"First": False, "Second": True}


async def test_a_highlight_of_another_book_is_not_found(
    client: AsyncClient, db_session: AsyncSession, test_highlight: models.Highlight
) -> None:
    another_book = await create_test_book(
        db_session=db_session, user_id=DEFAULT_USER_ID, title="Another book"
    )

    response = await client.put(url(another_book.id, test_highlight.id))

    assert response.status_code == status.HTTP_404_NOT_FOUND
    await db_session.refresh(test_highlight)
    assert test_highlight.starred_at is None


async def test_a_deleted_highlight_is_not_found(
    client: AsyncClient, db_session: AsyncSession, test_book: models.Book
) -> None:
    deleted = await plant_highlight(db_session, test_book, "Gone", deleted=True)

    response = await star(client, deleted)

    assert response.status_code == status.HTTP_404_NOT_FOUND


async def test_another_users_highlight_is_not_found_and_stays_as_it_is(
    client: AsyncClient, db_session: AsyncSession, test_book: models.Book
) -> None:
    their_book = await another_users_book(db_session)
    theirs = await plant_highlight(db_session, their_book, "Theirs")

    through_their_book = await star(client, theirs)
    through_my_book = await client.put(url(test_book.id, theirs.id))

    assert through_their_book.status_code == status.HTTP_404_NOT_FOUND
    assert through_my_book.status_code == status.HTTP_404_NOT_FOUND
    await db_session.refresh(theirs)
    assert theirs.starred_at is None


async def test_deleting_a_highlight_takes_its_star_away(
    client: AsyncClient, db_session: AsyncSession, test_highlight: models.Highlight
) -> None:
    await star(client, test_highlight)

    response = await client.request(
        "DELETE",
        f"/api/v1/books/{test_highlight.book_id}/highlight",
        json={"highlight_ids": [test_highlight.id]},
    )

    assert response.status_code == status.HTTP_200_OK
    await db_session.refresh(test_highlight)
    assert test_highlight.deleted_at is not None
    assert test_highlight.starred_at is None
