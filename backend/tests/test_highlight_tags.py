"""Tests for tagging a highlight."""

from fastapi import status
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from tests.conftest import BAD_REQUEST_BODY, create_test_book, plant_highlight

NOT_FOUND_BODY = {"error": "not_found", "message": "The requested resource was not found."}


async def _highlight_in_another_book(
    db_session: AsyncSession, test_user: models.User
) -> models.Highlight:
    other_book = await create_test_book(db_session, test_user.id, title="Another Book")
    return await plant_highlight(db_session, other_book, "A passage")


async def _tag_ids_of(db_session: AsyncSession, highlight: models.Highlight) -> list[int]:
    await db_session.refresh(highlight, ["tags"])
    return [tag.id for tag in highlight.tags]


class TestTagHighlight:
    async def test_a_highlight_refuses_another_books_tag(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        test_tag: models.Tag,
    ) -> None:
        highlight = await _highlight_in_another_book(db_session, test_user)

        response = await client.post(
            f"/api/v1/books/{highlight.book_id}/highlight/{highlight.id}/tag",
            json={"tag_id": test_tag.id},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.json() == BAD_REQUEST_BODY
        assert await _tag_ids_of(db_session, highlight) == []

    async def test_a_highlight_of_another_book_is_not_found_by_this_books_path(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        test_book: models.Book,
    ) -> None:
        highlight = await _highlight_in_another_book(db_session, test_user)

        response = await client.post(
            f"/api/v1/books/{test_book.id}/highlight/{highlight.id}/tag",
            json={"name": "Elsewhere"},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == NOT_FOUND_BODY
        assert await _tag_ids_of(db_session, highlight) == []
        book = await client.get(f"/api/v1/books/{test_book.id}")
        assert book.json()["tags"] == []

    async def test_a_highlight_takes_a_tag_of_its_own_book(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_highlight: models.Highlight,
        test_tag: models.Tag,
    ) -> None:
        response = await client.post(
            f"/api/v1/books/{test_highlight.book_id}/highlight/{test_highlight.id}/tag",
            json={"tag_id": test_tag.id},
        )

        assert response.status_code == status.HTTP_200_OK
        assert [tag["name"] for tag in response.json()["tags"]] == ["Test Tag"]
        assert await _tag_ids_of(db_session, test_highlight) == [test_tag.id]

    async def test_a_highlight_refuses_a_new_tag_with_a_blank_name(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_highlight: models.Highlight,
    ) -> None:
        response = await client.post(
            f"/api/v1/books/{test_book.id}/highlight/{test_highlight.id}/tag",
            json={"name": "   "},
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert [error["loc"][-1] for error in response.json()["detail"]] == ["name"]
        assert await _tag_ids_of(db_session, test_highlight) == []


class TestDeleteTag:
    async def test_deleting_a_tag_takes_it_off_its_highlights(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_highlight: models.Highlight,
        test_tag: models.Tag,
    ) -> None:
        book_id = test_highlight.book_id
        await client.post(
            f"/api/v1/books/{book_id}/highlight/{test_highlight.id}/tag",
            json={"tag_id": test_tag.id},
        )

        response = await client.delete(f"/api/v1/books/{book_id}/tag/{test_tag.id}")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert await _tag_ids_of(db_session, test_highlight) == []
        book = await client.get(f"/api/v1/books/{book_id}")
        assert book.json()["tags"] == []

    async def test_deleting_a_tag_twice_is_not_found(
        self, client: AsyncClient, test_tag: models.Tag
    ) -> None:
        path = f"/api/v1/books/{test_tag.book_id}/tag/{test_tag.id}"
        await client.delete(path)

        response = await client.delete(path)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == NOT_FOUND_BODY

    async def test_another_users_tag_is_not_found_and_stays(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        other_user: models.User,
    ) -> None:
        their_book = await create_test_book(db_session, other_user.id, title="Their Book")
        their_tag = models.Tag(book_id=their_book.id, user_id=other_user.id, name="Theirs")
        db_session.add(their_tag)
        await db_session.commit()

        response = await client.delete(f"/api/v1/books/{test_book.id}/tag/{their_tag.id}")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == NOT_FOUND_BODY
        assert await db_session.get(models.Tag, their_tag.id, populate_existing=True) is not None
