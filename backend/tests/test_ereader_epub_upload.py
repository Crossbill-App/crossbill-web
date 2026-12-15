"""Tests for the plugin's single-call book upload.

The upload handling it shares with the web upload is proven in test_book_upload.py; what
lives here is what the plugin route adds: the E-reader Book ID it sends, the page
count, and a repeated upload answered with the book it already made.
"""

from pathlib import Path

import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects.ids import UserId
from src.domain.library.entities.book import Book
from src.infrastructure.library.repositories.book_repository import BookRepository
from tests.conftest import create_test_book, stored_files

# md5(b"Uploaded Book|"), the id the plugin would compute from the fixture EPUB.
METADATA_EREADER_BOOK_ID = "1a302e17f7c2524b5565b2b24adc7cae"
SENT_EREADER_BOOK_ID = "ereader-computed-id"


async def upload(plugin_client: AsyncClient, content: bytes, **fields: str) -> Response:
    return await plugin_client.post(
        "/api/v1/ereader/books",
        files={"epub": ("book.epub", content, "application/epub+zip")},
        data=fields,
    )


async def book_count(db_session: AsyncSession) -> int:
    return await db_session.scalar(select(func.count()).select_from(models.Book)) or 0


@pytest.fixture
def lose_the_create_race(monkeypatch: pytest.MonkeyPatch) -> None:
    """The upload's first lookup misses a book another request creates right after it."""
    find = BookRepository.find_by_ereader_book_id
    misses = iter([True])

    async def missing_once(
        self: BookRepository, ereader_book_id: str, user_id: UserId
    ) -> Book | None:
        if next(misses, False):
            return None
        return await find(self, ereader_book_id, user_id)

    monkeypatch.setattr(BookRepository, "find_by_ereader_book_id", missing_once)


class TestEreaderBookUpload:
    async def test_upload_creates_the_book_and_answers_its_metadata(
        self,
        plugin_client: AsyncClient,
        epub_bytes: bytes,
        storage_dir: Path,
    ) -> None:
        response = await upload(plugin_client, epub_bytes, ereader_book_id=METADATA_EREADER_BOOK_ID)

        assert response.status_code == status.HTTP_200_OK, response.text
        body = response.json()
        assert body["title"] == "Uploaded Book"

        stored = await plugin_client.get(f"/api/v1/ereader/books/{METADATA_EREADER_BOOK_ID}")
        assert stored.json()["book_id"] == body["book_id"]

    async def test_a_repeated_upload_answers_the_existing_book(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        epub_bytes: bytes,
        storage_dir: Path,
    ) -> None:
        first = await upload(plugin_client, epub_bytes, ereader_book_id=METADATA_EREADER_BOOK_ID)

        second = await upload(plugin_client, epub_bytes, ereader_book_id=METADATA_EREADER_BOOK_ID)

        assert second.status_code == status.HTTP_200_OK, second.text
        assert second.json()["book_id"] == first.json()["book_id"]
        assert await book_count(db_session) == 1

    async def test_the_sent_ereader_book_id_wins_over_the_one_the_metadata_gives(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        epub_bytes: bytes,
        storage_dir: Path,
    ) -> None:
        response = await upload(plugin_client, epub_bytes, ereader_book_id=SENT_EREADER_BOOK_ID)

        row = await db_session.get(models.Book, response.json()["book_id"])
        assert row is not None
        assert row.ereader_book_id == SENT_EREADER_BOOK_ID
        missing = await plugin_client.get(f"/api/v1/ereader/books/{METADATA_EREADER_BOOK_ID}")
        assert missing.status_code == status.HTTP_404_NOT_FOUND

    async def test_the_page_count_is_stored(
        self,
        plugin_client: AsyncClient,
        client: AsyncClient,
        epub_bytes: bytes,
        storage_dir: Path,
    ) -> None:
        response = await upload(
            plugin_client, epub_bytes, ereader_book_id=METADATA_EREADER_BOOK_ID, page_count="312"
        )

        details = await client.get(f"/api/v1/books/{response.json()['book_id']}")
        assert details.json()["page_count"] == 312

    async def test_another_users_book_under_the_same_id_is_left_alone(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        epub_bytes: bytes,
        storage_dir: Path,
    ) -> None:
        stranger = models.User(email="stranger-ereader@test.com")
        db_session.add(stranger)
        await db_session.commit()
        theirs = await create_test_book(
            db_session,
            user_id=stranger.id,
            title="Theirs",
            ereader_book_id=METADATA_EREADER_BOOK_ID,
        )
        theirs_id = theirs.id

        response = await upload(plugin_client, epub_bytes, ereader_book_id=METADATA_EREADER_BOOK_ID)

        assert response.status_code == status.HTTP_200_OK, response.text
        assert response.json()["book_id"] != theirs_id

    async def test_an_upload_that_loses_a_create_race_answers_the_winners_book(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        test_user: models.User,
        epub_bytes: bytes,
        storage_dir: Path,
        lose_the_create_race: None,
    ) -> None:
        winner = await create_test_book(
            db_session,
            user_id=test_user.id,
            title="Winner",
            ereader_book_id=METADATA_EREADER_BOOK_ID,
        )
        winner_id = winner.id

        response = await upload(plugin_client, epub_bytes, ereader_book_id=METADATA_EREADER_BOOK_ID)

        assert response.status_code == status.HTTP_200_OK, response.text
        assert response.json()["book_id"] == winner_id
        assert await book_count(db_session) == 1
        assert stored_files(storage_dir) == []


class TestRejectedEreaderUploads:
    async def test_an_invalid_epub_is_rejected(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        storage_dir: Path,
    ) -> None:
        response = await upload(plugin_client, b"garbage bytes", ereader_book_id="some-book")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert await book_count(db_session) == 0

    async def test_an_upload_without_an_ereader_book_id_is_rejected(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        epub_bytes: bytes,
        storage_dir: Path,
    ) -> None:
        response = await upload(plugin_client, epub_bytes)

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert await book_count(db_session) == 0
