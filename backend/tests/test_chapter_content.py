"""Tests for chapter content endpoint."""

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src.domain.common.value_objects import CharacterOffset, CharacterRange
from src.models import Book
from tests.conftest import CreateBookFunc, create_test_chapter

# The heading and first paragraph of minimal.epub's first chapter.
CHAPTER_ONE_OPENING = CharacterRange(CharacterOffset(0), CharacterOffset(44))


class TestGetChapterContent:
    """Tests for GET /api/v1/chapters/{chapter_id}/content."""

    async def test_the_content_is_the_text_between_the_chapter_offsets(
        self, client: AsyncClient, db_session: AsyncSession, create_book: CreateBookFunc
    ) -> None:
        book = await create_book({"title": "Minimal"})
        chapter = await create_test_chapter(
            db_session, book, "Chapter One", chapter_number=1, offsets=CHAPTER_ONE_OPENING
        )

        response = await client.get(f"/api/v1/chapters/{chapter.id}/content")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["chapter_id"] == chapter.id
        assert data["chapter_name"] == "Chapter One"
        assert data["book_id"] == book.id
        assert data["content"] == "Chapter One\nThe lantern went out at midnight."

    async def test_get_chapter_content_not_found(
        self,
        client: AsyncClient,
    ) -> None:
        """Should return 404 for non-existent chapter."""
        response = await client.get("/api/v1/chapters/99999/content")
        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_a_chapter_without_offsets_has_no_content(
        self, client: AsyncClient, db_session: AsyncSession, create_book: CreateBookFunc
    ) -> None:
        book = await create_book({"title": "Minimal"})
        chapter = await create_test_chapter(db_session, book, "Chapter One", chapter_number=1)

        response = await client.get(f"/api/v1/chapters/{chapter.id}/content")

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    async def test_get_chapter_content_no_epub(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: Book,
    ) -> None:
        """Should return 404 when book has no EPUB file."""
        chapter = await create_test_chapter(
            db_session, test_book, "Chapter 1", chapter_number=1, offsets=CHAPTER_ONE_OPENING
        )

        response = await client.get(f"/api/v1/chapters/{chapter.id}/content")
        assert response.status_code == status.HTTP_404_NOT_FOUND
