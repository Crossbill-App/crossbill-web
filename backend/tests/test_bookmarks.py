"""Tests for bookmarks API endpoints."""

import pytest
from fastapi import status
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects.ids import HighlightId
from src.domain.reading.entities.bookmark import Bookmark
from src.infrastructure.reading.repositories.bookmark_repository import BookmarkRepository
from tests.conftest import (
    chapter_row,
    create_bookmark,
    create_test_book,
    create_test_highlight,
    recorded_statements,
)

# Default user ID used by services (matches conftest default user)
DEFAULT_USER_ID = 1


# --- Fixtures for common test data ---


@pytest.fixture
async def test_highlight(db_session: AsyncSession, test_book: models.Book) -> models.Highlight:
    """Create a test highlight for the test book."""
    return await create_test_highlight(
        db_session=db_session,
        book=test_book,
        user_id=DEFAULT_USER_ID,
        text="Test highlight",
        datetime_str="2024-01-15 14:30:22",
    )


@pytest.fixture
async def test_bookmark(
    db_session: AsyncSession, test_highlight: models.Highlight
) -> models.Bookmark:
    """Create a test bookmark on the test highlight."""
    return await create_bookmark(db_session, test_highlight)


@pytest.fixture
async def test_chapter(db_session: AsyncSession, test_book: models.Book) -> models.Chapter:
    """Create a test chapter for the test book."""
    chapter = chapter_row(book_id=test_book.id, name="Chapter 1")
    db_session.add(chapter)
    await db_session.commit()
    await db_session.refresh(chapter)
    return chapter


class TestCreateBookmark:
    """Test suite for POST /books/:id/bookmark endpoint."""

    async def test_create_bookmark_success(
        self,
        client: AsyncClient,
        test_book: models.Book,
        test_highlight: models.Highlight,
    ) -> None:
        """Test successful creation of a bookmark."""
        response = await client.post(
            f"/api/v1/books/{test_book.id}/bookmarks",
            json={"highlight_id": test_highlight.id},
        )

        assert response.status_code == status.HTTP_201_CREATED
        data = response.json()
        assert data["book_id"] == test_book.id
        assert data["highlight_id"] == test_highlight.id
        assert "created_at" in data

        listed = await client.get(f"/api/v1/books/{test_book.id}/bookmarks")
        assert [(b["id"], b["book_id"], b["highlight_id"]) for b in listed.json()["items"]] == [
            (data["id"], test_book.id, test_highlight.id)
        ]

    async def test_create_bookmark_duplicate(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_highlight: models.Highlight,
    ) -> None:
        """Test creating a duplicate bookmark returns existing bookmark."""
        # Create first bookmark
        response1 = await client.post(
            f"/api/v1/books/{test_book.id}/bookmarks",
            json={"highlight_id": test_highlight.id},
        )
        assert response1.status_code == status.HTTP_201_CREATED
        data1 = response1.json()

        # Try to create duplicate bookmark
        response2 = await client.post(
            f"/api/v1/books/{test_book.id}/bookmarks",
            json={"highlight_id": test_highlight.id},
        )
        assert response2.status_code == status.HTTP_201_CREATED
        data2 = response2.json()

        # Should return the same bookmark
        assert data1["id"] == data2["id"]

        # Verify only one bookmark exists
        result = await db_session.execute(
            select(models.Bookmark).filter_by(highlight_id=test_highlight.id)
        )
        bookmarks = result.scalars().all()
        assert len(bookmarks) == 1

    async def test_create_bookmark_book_not_found(self, client: AsyncClient) -> None:
        """Test creating a bookmark for non-existent book."""
        response = await client.post(
            "/api/v1/books/99999/bookmarks",
            json={"highlight_id": 1},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_create_bookmark_highlight_not_found(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        """Test creating a bookmark for non-existent highlight."""
        response = await client.post(
            f"/api/v1/books/{test_book.id}/bookmarks",
            json={"highlight_id": 99999},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_create_bookmark_highlight_belongs_to_different_book(
        self, client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        """Test creating a bookmark for a highlight that belongs to a different book."""
        # Create a second book with a highlight
        book2 = await create_test_book(
            db_session=db_session,
            user_id=DEFAULT_USER_ID,
            title="Test Book 2",
            author="Test Author 2",
        )
        highlight = await create_test_highlight(
            db_session=db_session,
            book=book2,
            user_id=DEFAULT_USER_ID,
            text="Test highlight",
            datetime_str="2024-01-15 14:30:22",
        )

        # Try to create bookmark for test_book with highlight from book2
        response = await client.post(
            f"/api/v1/books/{test_book.id}/bookmarks",
            json={"highlight_id": highlight.id},
        )

        # A highlight owned by another book is treated as not found (404).
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestDeleteBookmark:
    """Test suite for DELETE /books/:id/bookmarks/:bookmark_id endpoint."""

    async def test_delete_bookmark_success(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_bookmark: models.Bookmark,
    ) -> None:
        """Test successful deletion of a bookmark."""
        bookmark_id = test_bookmark.id

        response = await client.delete(f"/api/v1/books/{test_book.id}/bookmarks/{bookmark_id}")

        assert response.status_code == status.HTTP_200_OK

        # Verify bookmark was deleted
        result = await db_session.execute(select(models.Bookmark).filter_by(id=bookmark_id))
        deleted_bookmark = result.scalar_one_or_none()
        assert deleted_bookmark is None

    async def test_deleting_a_bookmark_takes_one_statement(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_bookmark: models.Bookmark,
    ) -> None:
        with recorded_statements(db_session) as statements:
            response = await client.delete(
                f"/api/v1/books/{test_book.id}/bookmarks/{test_bookmark.id}"
            )

        assert response.status_code == status.HTTP_200_OK
        assert [statement.split()[0] for statement in statements] == ["DELETE"]

    async def test_delete_bookmark_idempotent(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        """Test that deleting a non-existent bookmark is idempotent (returns 200)."""
        response = await client.delete(f"/api/v1/books/{test_book.id}/bookmarks/99999")

        # Should succeed (idempotent operation)
        assert response.status_code == status.HTTP_200_OK

    async def test_deleting_another_users_bookmark_leaves_it_in_place(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        other_user: models.User,
    ) -> None:
        other_book = await create_test_book(
            db_session=db_session, user_id=other_user.id, title="Not yours"
        )
        other_highlight = await create_test_highlight(
            db_session=db_session,
            book=other_book,
            user_id=other_user.id,
            text="Their highlight",
            datetime_str="2024-01-15 14:30:22",
        )
        their_bookmark = await create_bookmark(db_session, other_highlight)

        response = await client.delete(
            f"/api/v1/books/{test_book.id}/bookmarks/{their_bookmark.id}"
        )

        assert response.status_code == status.HTTP_200_OK
        result = await db_session.execute(select(models.Bookmark).filter_by(id=their_bookmark.id))
        assert result.scalar_one_or_none() is not None

    async def test_another_users_bookmark_deleted_through_their_book_is_not_found_and_stays(
        self, client: AsyncClient, db_session: AsyncSession, other_user: models.User
    ) -> None:
        their_book = await create_test_book(
            db_session=db_session, user_id=other_user.id, title="Not yours"
        )
        their_highlight = await create_test_highlight(
            db_session=db_session,
            book=their_book,
            user_id=other_user.id,
            text="Their highlight",
            datetime_str="2024-01-15 14:30:22",
        )
        their_bookmark = await create_bookmark(db_session, their_highlight)

        response = await client.delete(
            f"/api/v1/books/{their_book.id}/bookmarks/{their_bookmark.id}"
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        result = await db_session.execute(select(models.Bookmark).filter_by(id=their_bookmark.id))
        assert result.scalar_one_or_none() is not None

    async def test_delete_bookmark_book_not_found(self, client: AsyncClient) -> None:
        """Test deleting a bookmark for non-existent book."""
        response = await client.delete("/api/v1/books/99999/bookmarks/1")

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestGetBookmarks:
    """Test suite for GET /books/:id/bookmarks endpoint."""

    async def test_get_bookmarks_success(
        self, client: AsyncClient, db_session: AsyncSession, test_book: models.Book
    ) -> None:
        """Test successful retrieval of bookmarks."""
        # Create multiple highlights and bookmarks for the test
        highlight1 = await create_test_highlight(
            db_session=db_session,
            book=test_book,
            user_id=DEFAULT_USER_ID,
            text="Highlight 1",
            datetime_str="2024-01-15 14:30:22",
        )
        highlight2 = await create_test_highlight(
            db_session=db_session,
            book=test_book,
            user_id=DEFAULT_USER_ID,
            text="Highlight 2",
            datetime_str="2024-01-15 15:00:00",
        )

        bookmark1 = await create_bookmark(db_session, highlight1)
        bookmark2 = await create_bookmark(db_session, highlight2)

        response = await client.get(f"/api/v1/books/{test_book.id}/bookmarks")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "items" in data
        assert len(data["items"]) == 2

        assert {(b["id"], b["book_id"], b["highlight_id"]) for b in data["items"]} == {
            (bookmark1.id, test_book.id, highlight1.id),
            (bookmark2.id, test_book.id, highlight2.id),
        }

    async def test_get_bookmarks_empty(self, client: AsyncClient, test_book: models.Book) -> None:
        """Test getting bookmarks when book has none."""
        response = await client.get(f"/api/v1/books/{test_book.id}/bookmarks")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "items" in data
        assert len(data["items"]) == 0

    async def test_get_bookmarks_book_not_found(self, client: AsyncClient) -> None:
        """Test getting bookmarks for non-existent book."""
        response = await client.get("/api/v1/books/99999/bookmarks")

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestBookDetailsWithBookmarks:
    """Test suite for bookmarks in book details endpoint."""

    async def test_book_details_includes_bookmarks(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_chapter: models.Chapter,
    ) -> None:
        """Test that GET /books/:id includes bookmarks in the response."""
        # Create highlights with chapter association
        highlight1 = await create_test_highlight(
            db_session=db_session,
            book=test_book,
            user_id=DEFAULT_USER_ID,
            chapter_id=test_chapter.id,
            text="Highlight 1",
            datetime_str="2024-01-15 14:30:22",
        )
        highlight2 = await create_test_highlight(
            db_session=db_session,
            book=test_book,
            user_id=DEFAULT_USER_ID,
            chapter_id=test_chapter.id,
            text="Highlight 2",
            datetime_str="2024-01-15 15:00:00",
        )

        bookmark1 = await create_bookmark(db_session, highlight1)
        bookmark2 = await create_bookmark(db_session, highlight2)

        response = await client.get(f"/api/v1/books/{test_book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        # Verify bookmarks are included
        assert "bookmarks" in data
        assert len(data["bookmarks"]) == 2

        # Verify bookmark data
        bookmark_ids = {b["id"] for b in data["bookmarks"]}
        assert bookmark1.id in bookmark_ids
        assert bookmark2.id in bookmark_ids

        # Verify bookmark details
        for bookmark in data["bookmarks"]:
            assert "id" in bookmark
            assert "book_id" in bookmark
            assert "highlight_id" in bookmark
            assert "created_at" in bookmark
            assert bookmark["book_id"] == test_book.id

    async def test_book_details_empty_bookmarks(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        """Test that GET /books/:id returns empty bookmarks list when no bookmarks exist."""
        response = await client.get(f"/api/v1/books/{test_book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        # Verify bookmarks field exists but is empty
        assert "bookmarks" in data
        assert len(data["bookmarks"]) == 0


class TestBookmarkCascadeDelete:
    """Test suite for cascade deletion of bookmarks."""

    async def test_bookmark_deleted_when_book_deleted(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_bookmark: models.Bookmark,
    ) -> None:
        """Test that bookmarks are deleted when book is deleted."""
        bookmark_id = test_bookmark.id

        response = await client.delete(f"/api/v1/books/{test_book.id}")
        assert response.status_code == status.HTTP_204_NO_CONTENT

        # Verify bookmark was cascade deleted
        result = await db_session.execute(select(models.Bookmark).filter_by(id=bookmark_id))
        deleted_bookmark = result.scalar_one_or_none()
        assert deleted_bookmark is None

    async def test_bookmark_deleted_when_highlight_deleted(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_highlight: models.Highlight,
        test_bookmark: models.Bookmark,
    ) -> None:
        """Test that bookmarks are deleted when highlight is deleted."""
        bookmark_id = test_bookmark.id

        # Soft delete the highlight
        payload = {"highlight_ids": [test_highlight.id]}
        response = await client.request(
            "DELETE", f"/api/v1/books/{test_book.id}/highlight", json=payload
        )
        assert response.status_code == status.HTTP_200_OK

        # Verify bookmark was deleted when highlight was soft deleted
        result = await db_session.execute(select(models.Bookmark).filter_by(id=bookmark_id))
        deleted_bookmark = result.scalar_one_or_none()
        assert deleted_bookmark is None


@pytest.fixture
def lose_the_create_race(monkeypatch: pytest.MonkeyPatch) -> None:
    """The create's first lookup misses a bookmark another request inserts right after it."""
    find = BookmarkRepository.find_by_highlight
    misses = iter([True])

    async def missing_once(self: BookmarkRepository, highlight_id: HighlightId) -> Bookmark | None:
        if next(misses, False):
            return None
        return await find(self, highlight_id)

    monkeypatch.setattr(BookmarkRepository, "find_by_highlight", missing_once)


class TestOneBookmarkPerHighlight:
    @pytest.mark.usefixtures("lose_the_create_race")
    async def test_a_create_that_loses_the_race_answers_the_winning_bookmark(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_bookmark: models.Bookmark,
    ) -> None:
        book_id, bookmark_id, highlight_id = (
            test_book.id,
            test_bookmark.id,
            test_bookmark.highlight_id,
        )

        response = await client.post(
            f"/api/v1/books/{book_id}/bookmarks", json={"highlight_id": highlight_id}
        )

        assert response.status_code == status.HTTP_201_CREATED, response.text
        data = response.json()
        assert (data["id"], data["book_id"], data["highlight_id"]) == (
            bookmark_id,
            book_id,
            highlight_id,
        )
        count = await db_session.scalar(select(func.count()).select_from(models.Bookmark))
        assert count == 1


class TestDeleteBookmarkThroughAnotherBook:
    """DELETE /books/:id/bookmarks/:bookmark_id when the bookmark is in another book."""

    async def test_deleting_a_bookmark_through_another_of_the_users_books_is_not_found(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_bookmark: models.Bookmark,
    ) -> None:
        another_book = await create_test_book(
            db_session=db_session, user_id=DEFAULT_USER_ID, title="Another book"
        )

        response = await client.delete(
            f"/api/v1/books/{another_book.id}/bookmarks/{test_bookmark.id}"
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        listed = await client.get(f"/api/v1/books/{test_book.id}/bookmarks")
        assert [b["id"] for b in listed.json()["items"]] == [test_bookmark.id]
