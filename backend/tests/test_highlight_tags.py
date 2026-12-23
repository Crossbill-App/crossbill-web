"""Tests for tagging a highlight."""

import pytest
from fastapi import status
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.infrastructure.reading.repositories.highlight_store import HighlightStore
from tests.conftest import (
    BAD_REQUEST_BODY,
    create_test_book,
    plant_highlight,
    recorded_statements,
)

NOT_FOUND_BODY = {"error": "not_found", "message": "The requested resource was not found."}


async def _highlight_in_another_book(
    db_session: AsyncSession, test_user: models.User
) -> models.Highlight:
    other_book = await create_test_book(db_session, test_user.id, title="Another Book")
    return await plant_highlight(db_session, other_book, "A passage")


@pytest.fixture
async def their_tag(db_session: AsyncSession, other_user: models.User) -> models.Tag:
    their_book = await create_test_book(db_session, other_user.id, title="Their Book")
    tag = models.Tag(book_id=their_book.id, user_id=other_user.id, name="Theirs")
    db_session.add(tag)
    await db_session.commit()
    return tag


async def _tag_in_the_book_of(db_session: AsyncSession, highlight: models.Highlight) -> models.Tag:
    tag = models.Tag(book_id=highlight.book_id, user_id=highlight.user_id, name="Its Own")
    db_session.add(tag)
    await db_session.commit()
    return tag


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

    async def test_a_highlight_of_another_book_takes_no_tag_by_id_through_this_books_path(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        test_book: models.Book,
    ) -> None:
        highlight = await _highlight_in_another_book(db_session, test_user)
        tag = await _tag_in_the_book_of(db_session, highlight)

        response = await client.post(
            f"/api/v1/books/{test_book.id}/highlight/{highlight.id}/tag",
            json={"tag_id": tag.id},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == NOT_FOUND_BODY
        assert await _tag_ids_of(db_session, highlight) == []

    async def test_a_highlight_of_another_book_keeps_its_tag_through_this_books_path(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        test_book: models.Book,
    ) -> None:
        highlight = await _highlight_in_another_book(db_session, test_user)
        tag = await _tag_in_the_book_of(db_session, highlight)
        await client.post(
            f"/api/v1/books/{highlight.book_id}/highlight/{highlight.id}/tag",
            json={"tag_id": tag.id},
        )

        response = await client.delete(
            f"/api/v1/books/{test_book.id}/highlight/{highlight.id}/tag/{tag.id}"
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == NOT_FOUND_BODY
        assert await _tag_ids_of(db_session, highlight) == [tag.id]

    async def test_a_highlight_gives_up_a_tag_through_its_own_books_path(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_highlight: models.Highlight,
        test_tag: models.Tag,
    ) -> None:
        await client.post(
            f"/api/v1/books/{test_highlight.book_id}/highlight/{test_highlight.id}/tag",
            json={"tag_id": test_tag.id},
        )

        response = await client.delete(
            f"/api/v1/books/{test_highlight.book_id}/highlight/{test_highlight.id}"
            f"/tag/{test_tag.id}"
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["tags"] == []
        assert await _tag_ids_of(db_session, test_highlight) == []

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

    async def test_a_tag_costs_the_same_reads_however_much_it_is_used(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_highlight: models.Highlight,
        test_tag: models.Tag,
        test_tag_group: models.TagGroup,
    ) -> None:
        async def statements_to_tag(highlight: models.Highlight) -> list[str]:
            with recorded_statements(db_session) as statements:
                response = await client.post(
                    f"/api/v1/books/{test_book.id}/highlight/{highlight.id}/tag",
                    json={"tag_id": test_tag.id},
                )
            assert [tag["id"] for tag in response.json()["tags"]] == [test_tag.id]
            return statements

        other_highlight = await plant_highlight(db_session, test_book, "Another passage")
        unused = await statements_to_tag(test_highlight)
        test_tag.tag_group_id = test_tag_group.id
        await db_session.commit()

        assert await statements_to_tag(other_highlight) == unused

    async def test_a_tag_given_by_id_outlasts_the_request(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_highlight: models.Highlight,
        test_tag: models.Tag,
    ) -> None:
        """The app shares the test's session, so a rollback discards what it left uncommitted."""
        await client.post(
            f"/api/v1/books/{test_highlight.book_id}/highlight/{test_highlight.id}/tag",
            json={"tag_id": test_tag.id},
        )
        await db_session.rollback()

        assert await _tag_ids_of(db_session, test_highlight) == [test_tag.id]

    async def test_a_tag_given_by_name_outlasts_the_request(
        self, client: AsyncClient, db_session: AsyncSession, test_highlight: models.Highlight
    ) -> None:
        response = await client.post(
            f"/api/v1/books/{test_highlight.book_id}/highlight/{test_highlight.id}/tag",
            json={"name": "Coined"},
        )
        await db_session.rollback()

        assert await _tag_ids_of(db_session, test_highlight) == [
            tag["id"] for tag in response.json()["tags"]
        ]
        assert [tag["name"] for tag in response.json()["tags"]] == ["Coined"]

    async def test_a_tag_coined_for_a_link_that_fails_is_not_kept(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_highlight: models.Highlight,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The app shares the test's session, so a rollback discards what it left uncommitted."""

        async def failing_link(*_args: object, **_kwargs: object) -> bool:
            raise RuntimeError("boom")

        monkeypatch.setattr(HighlightStore, "add_tag_to_highlight", failing_link)
        with pytest.raises(RuntimeError):
            await client.post(
                f"/api/v1/books/{test_highlight.book_id}/highlight/{test_highlight.id}/tag",
                json={"name": "Coined"},
            )
        await db_session.rollback()

        assert (
            await db_session.scalar(select(models.Tag).where(models.Tag.name == "Coined")) is None
        )

    async def test_a_tag_given_up_stays_given_up_after_the_request(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_highlight: models.Highlight,
        test_tag: models.Tag,
    ) -> None:
        await db_session.refresh(test_highlight, ["tags"])
        test_highlight.tags.append(test_tag)
        await db_session.commit()

        await client.delete(
            f"/api/v1/books/{test_highlight.book_id}/highlight/{test_highlight.id}"
            f"/tag/{test_tag.id}"
        )
        await db_session.rollback()

        assert await _tag_ids_of(db_session, test_highlight) == []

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
        their_tag: models.Tag,
    ) -> None:
        response = await client.delete(f"/api/v1/books/{test_book.id}/tag/{their_tag.id}")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == NOT_FOUND_BODY
        assert await db_session.get(models.Tag, their_tag.id, populate_existing=True) is not None

    async def test_another_users_tag_deleted_through_their_book_is_not_found_and_stays(
        self, client: AsyncClient, db_session: AsyncSession, their_tag: models.Tag
    ) -> None:
        response = await client.delete(f"/api/v1/books/{their_tag.book_id}/tag/{their_tag.id}")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert await db_session.get(models.Tag, their_tag.id, populate_existing=True) is not None

    async def test_a_tag_deleted_through_another_of_the_users_books_is_not_found_and_stays(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        test_tag: models.Tag,
    ) -> None:
        another_book = await create_test_book(db_session, test_user.id, title="Another Book")

        response = await client.delete(f"/api/v1/books/{another_book.id}/tag/{test_tag.id}")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert response.json() == NOT_FOUND_BODY
        assert await db_session.get(models.Tag, test_tag.id, populate_existing=True) is not None

    async def test_deleting_a_tag_takes_one_statement(
        self, client: AsyncClient, db_session: AsyncSession, test_tag: models.Tag
    ) -> None:
        with recorded_statements(db_session) as statements:
            response = await client.delete(f"/api/v1/books/{test_tag.book_id}/tag/{test_tag.id}")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert [statement.split()[0] for statement in statements] == ["DELETE"]
