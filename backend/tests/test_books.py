"""Tests for books API endpoints."""

from datetime import UTC, datetime
from pathlib import Path
from typing import NamedTuple

import pytest
from fastapi import status
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects import CharacterOffset, CharacterRange
from src.infrastructure.semantic.repositories.embedding_repository import EmbeddingRepository
from tests.conftest import (
    CreateBookFunc,
    attach_minimal_epub,
    chapter_row,
    create_test_book,
    create_test_chapter,
    create_test_highlight,
    create_test_reading_session,
    recorded_statements,
)
from tests.minimal_epub import CH1_P1, PLACEABLE_END
from tests.push_helpers import page_view
from tests.semantic_helpers import embed_highlight, plant_embedded_highlight, push_highlights
from tests.test_book_upload import upload

# Default user ID used by services (matches conftest default user)
DEFAULT_USER_ID = 1


class BookWithChapter(NamedTuple):
    book: models.Book
    chapter: models.Chapter


class BookWithHighlights(NamedTuple):
    book: models.Book
    highlights: list[models.Highlight]


class BookWithChapterAndHighlights(NamedTuple):
    book: models.Book
    chapter: models.Chapter
    highlights: list[models.Highlight]


@pytest.fixture
async def test_book_with_isbn(db_session: AsyncSession) -> models.Book:
    return await create_test_book(
        db_session=db_session,
        user_id=DEFAULT_USER_ID,
        title="Test Book",
        authors="Test Author",
        isbn="1234567890",
    )


@pytest.fixture
async def book_with_chapter(db_session: AsyncSession) -> BookWithChapter:
    book = await create_test_book(
        db_session=db_session,
        user_id=DEFAULT_USER_ID,
        title="Test Book",
        authors="Test Author",
    )
    chapter = chapter_row(book_id=book.id, name="Chapter 1")
    db_session.add(chapter)
    await db_session.commit()
    await db_session.refresh(chapter)
    return BookWithChapter(book=book, chapter=chapter)


@pytest.fixture
async def book_with_highlights(db_session: AsyncSession) -> BookWithHighlights:
    book = await create_test_book(
        db_session=db_session,
        user_id=DEFAULT_USER_ID,
        title="Test Book",
        authors="Test Author",
    )
    highlight1 = await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=DEFAULT_USER_ID,
        text="Highlight 1",
        datetime_str="2024-01-15 14:30:22",
    )
    highlight2 = await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=DEFAULT_USER_ID,
        text="Highlight 2",
        datetime_str="2024-01-15 15:00:00",
    )
    return BookWithHighlights(book=book, highlights=[highlight1, highlight2])


@pytest.fixture
async def book_with_chapter_and_highlight(db_session: AsyncSession) -> BookWithChapterAndHighlights:
    book = await create_test_book(
        db_session=db_session,
        user_id=DEFAULT_USER_ID,
        title="Test Book",
        authors="Test Author",
        isbn="1234567890",
    )
    chapter = chapter_row(book_id=book.id, name="Chapter 1")
    db_session.add(chapter)
    await db_session.commit()
    await db_session.refresh(chapter)

    highlight = await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=DEFAULT_USER_ID,
        chapter_id=chapter.id,
        text="Test highlight",
        datetime_str="2024-01-15 14:30:22",
    )
    return BookWithChapterAndHighlights(book=book, chapter=chapter, highlights=[highlight])


@pytest.fixture
async def book_with_deleted_highlight(db_session: AsyncSession) -> BookWithHighlights:
    book = await create_test_book(
        db_session=db_session,
        user_id=DEFAULT_USER_ID,
        title="Test Book",
        authors="Test Author",
        isbn="1234567890",
    )
    highlight = await create_test_highlight(
        db_session=db_session,
        book=book,
        user_id=DEFAULT_USER_ID,
        text="Deleted Highlight",
        datetime_str="2024-01-15 14:30:22",
        deleted_at=datetime.now(UTC),
    )
    return BookWithHighlights(book=book, highlights=[highlight])


class TestDeleteBook:
    """Test suite for DELETE /books/:id endpoint."""

    async def test_delete_book_success(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter_and_highlight: BookWithChapterAndHighlights,
    ) -> None:
        """Test successful deletion of a book."""
        book = book_with_chapter_and_highlight.book

        response = await client.delete(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_204_NO_CONTENT

        # Verify book was deleted (cascade delete should handle chapters and highlights)
        result = await db_session.execute(select(models.Book).filter_by(id=book.id))
        deleted_book = result.scalar_one_or_none()
        assert deleted_book is None

        # Verify chapters were deleted
        result = await db_session.execute(select(models.Chapter).filter_by(book_id=book.id))
        chapters = result.scalars().all()
        assert len(chapters) == 0

        # Verify highlights were deleted
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        highlights = result.scalars().all()
        assert len(highlights) == 0

    async def test_deleting_a_book_takes_its_tags_and_their_links(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_highlight: models.Highlight,
        test_tag: models.Tag,
        test_tag_group: models.TagGroup,
    ) -> None:
        await db_session.refresh(test_highlight, ["tags"])
        test_highlight.tags.append(test_tag)
        test_tag.tag_group_id = test_tag_group.id
        await db_session.commit()
        db_session.expunge_all()

        response = await client.delete(f"/api/v1/books/{test_tag.book_id}")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert (await db_session.execute(select(models.highlight_tags))).all() == []
        assert (await db_session.scalars(select(models.Tag))).all() == []
        assert (await db_session.scalars(select(models.TagGroup))).all() == []

    async def test_delete_book_cascades_to_its_embeddings_only(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter_and_highlight: BookWithChapterAndHighlights,
    ) -> None:
        """Deleting a book must not leave its embeddings orphaned.

        Book deletion is a database-level cascade with no per-row application
        hook, so the foreign keys are the only thing that prunes them. Without
        them they would survive until the next backfill.
        """
        book = book_with_chapter_and_highlight.book
        doomed = book_with_chapter_and_highlight.highlights[0]
        survivor = await create_test_book(db_session, user_id=DEFAULT_USER_ID, title="Keep me")
        kept = await create_test_highlight(
            db_session,
            survivor,
            DEFAULT_USER_ID,
            text="keep",
            datetime_str="2024-01-15 14:30:22",
        )
        for target, highlight in ((book, doomed), (survivor, kept)):
            db_session.add(
                models.Embedding(
                    user_id=DEFAULT_USER_ID,
                    highlight_id=highlight.id,
                    book_id=target.id,
                    embedding=[0.1, 0.2],
                    model_name="bge-m3",
                    model_version="1",
                    content_hash="h" * 64,
                )
            )
        await db_session.commit()

        response = await client.delete(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_204_NO_CONTENT
        remaining = (await db_session.execute(select(models.Embedding))).scalars().all()
        assert [row.book_id for row in remaining] == [survivor.id]

    async def test_delete_book_not_found(self, client: AsyncClient) -> None:
        """Test deletion of non-existent book."""
        response = await client.delete("/api/v1/books/99999")

        assert response.status_code == status.HTTP_404_NOT_FOUND
        data = response.json()
        assert "not found" in data["message"].lower()


class TestDeleteHighlights:
    """Test suite for DELETE /books/:id/highlight endpoint."""

    async def test_deleting_highlights_removes_their_embeddings(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_highlights: BookWithHighlights,
    ) -> None:
        """No FK can reach this: deleting a highlight is an UPDATE, so nothing cascades.

        The use case has to remove them explicitly, or they linger in the index
        until the next backfill.
        """
        book = book_with_highlights.book
        deleted, kept = book_with_highlights.highlights
        for highlight in (deleted, kept):
            await embed_highlight(db_session, book, highlight)

        response = await client.request(
            "DELETE",
            f"/api/v1/books/{book.id}/highlight",
            json={"highlight_ids": [deleted.id]},
        )

        assert response.status_code == status.HTTP_200_OK
        remaining = (await db_session.scalars(select(models.Embedding.highlight_id))).all()
        assert list(remaining) == [kept.id]

    async def test_leaves_embeddings_of_highlights_it_did_not_delete(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_highlights: BookWithHighlights,
    ) -> None:
        """The requested ids are unverified input, so only what was deleted may be pruned.

        A stranger's id used to erase their embedding while their highlight
        stayed live — their content silently vanished from semantic search until
        a full backfill. An id of one's own from another book did the same.
        """
        book = book_with_highlights.book
        mine, _ = book_with_highlights.highlights
        await embed_highlight(db_session, book, mine)

        victim = models.User(email="victim@test.com")
        db_session.add(victim)
        await db_session.commit()
        await db_session.refresh(victim)
        their_book = await create_test_book(
            db_session=db_session, user_id=victim.id, title="Someone else's"
        )
        theirs = await plant_embedded_highlight(db_session, their_book, "theirs")

        my_other_book = await create_test_book(
            db_session=db_session, user_id=DEFAULT_USER_ID, title="My other book"
        )
        elsewhere = await plant_embedded_highlight(db_session, my_other_book, "elsewhere")

        response = await client.request(
            "DELETE",
            f"/api/v1/books/{book.id}/highlight",
            json={"highlight_ids": [mine.id, theirs.id, elsewhere.id]},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["deleted_count"] == 1
        surviving = (await db_session.scalars(select(models.Embedding.highlight_id))).all()
        assert set(surviving) == {theirs.id, elsewhere.id}
        for untouched in (theirs, elsewhere):
            await db_session.refresh(untouched)
            assert untouched.deleted_at is None

    async def test_embedding_cleanup_failure_does_not_fail_the_delete(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_highlights: BookWithHighlights,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """The delete commits first, and the two are not one transaction.

        Embedding bookkeeping must never fail a user write; the backfill sweep
        reconciles what this leaves behind. The app shares the test's session, so
        the rollback discards whatever the request left uncommitted.
        """
        book = book_with_highlights.book
        target, _ = book_with_highlights.highlights
        await embed_highlight(db_session, book, target)

        async def broken_delete_for(*_args: object, **_kwargs: object) -> None:
            raise RuntimeError("boom")

        monkeypatch.setattr(EmbeddingRepository, "delete_for", broken_delete_for)
        response = await client.request(
            "DELETE",
            f"/api/v1/books/{book.id}/highlight",
            json={"highlight_ids": [target.id]},
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["deleted_count"] == 1
        await db_session.rollback()
        await db_session.refresh(target)
        assert target.deleted_at is not None

    async def test_delete_highlights_success(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_highlights: BookWithHighlights,
    ) -> None:
        """Test successful deletion of highlights."""
        book = book_with_highlights.book
        highlight1, highlight2 = book_with_highlights.highlights

        payload = {"highlight_ids": [highlight1.id, highlight2.id]}
        response = await client.request(
            "DELETE", f"/api/v1/books/{book.id}/highlight", json=payload
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["success"] is True
        assert data["deleted_count"] == 2
        assert "Successfully deleted 2 highlight(s)" in data["message"]

        # Verify highlights were deleted
        await db_session.refresh(highlight1)
        await db_session.refresh(highlight2)
        assert highlight1.deleted_at is not None
        assert highlight2.deleted_at is not None

    async def test_delete_highlights_partial(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_highlights: BookWithHighlights,
    ) -> None:
        """Test deletion of subset of highlights."""
        book = book_with_highlights.book
        highlight1, highlight2 = book_with_highlights.highlights

        payload = {"highlight_ids": [highlight1.id]}
        response = await client.request(
            "DELETE", f"/api/v1/books/{book.id}/highlight", json=payload
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["deleted_count"] == 1

        # Verify only first highlight was deleted
        await db_session.refresh(highlight1)
        await db_session.refresh(highlight2)
        assert highlight1.deleted_at is not None
        assert highlight2.deleted_at is None

    async def test_delete_highlights_already_deleted(
        self,
        client: AsyncClient,
        book_with_deleted_highlight: BookWithHighlights,
    ) -> None:
        """Test deletion of already deleted highlights."""
        book = book_with_deleted_highlight.book
        highlight = book_with_deleted_highlight.highlights[0]

        payload = {"highlight_ids": [highlight.id]}
        response = await client.request(
            "DELETE", f"/api/v1/books/{book.id}/highlight", json=payload
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["deleted_count"] == 0  # Should not count already deleted highlights

    async def test_delete_highlights_wrong_book(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """Test deletion of highlights with wrong book ID."""
        # Create two books - this test needs specific setup for cross-book verification
        book1 = await create_test_book(
            db_session=db_session,
            user_id=DEFAULT_USER_ID,
            title="Book 1",
            authors="Author 1",
        )
        book2 = await create_test_book(
            db_session=db_session,
            user_id=DEFAULT_USER_ID,
            title="Book 2",
            authors="Author 2",
        )

        highlight1 = await create_test_highlight(
            db_session=db_session,
            book=book1,
            user_id=DEFAULT_USER_ID,
            text="Highlight from Book 1",
            datetime_str="2024-01-15 14:30:22",
        )

        # Try to delete book1's highlight using book2's ID
        payload = {"highlight_ids": [highlight1.id]}
        response = await client.request(
            "DELETE", f"/api/v1/books/{book2.id}/highlight", json=payload
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["deleted_count"] == 0  # Should not delete highlights from different book

        # Verify highlight was not deleted
        await db_session.refresh(highlight1)
        assert highlight1.deleted_at is None

    async def test_another_users_highlight_deleted_through_their_book_is_not_found_and_stays(
        self, client: AsyncClient, db_session: AsyncSession, other_user: models.User
    ) -> None:
        their_book = await create_test_book(
            db_session=db_session, user_id=other_user.id, title="Not yours"
        )
        theirs = await create_test_highlight(
            db_session=db_session,
            book=their_book,
            user_id=other_user.id,
            text="Their highlight",
            datetime_str="2024-01-15 14:30:22",
        )

        response = await client.request(
            "DELETE",
            f"/api/v1/books/{their_book.id}/highlight",
            json={"highlight_ids": [theirs.id]},
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        await db_session.refresh(theirs)
        assert theirs.deleted_at is None

    async def test_deleting_highlights_does_not_read_the_book(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_highlights: BookWithHighlights,
    ) -> None:
        book = book_with_highlights.book
        payload = {"highlight_ids": [h.id for h in book_with_highlights.highlights]}

        with recorded_statements(db_session) as statements:
            response = await client.request(
                "DELETE", f"/api/v1/books/{book.id}/highlight", json=payload
            )

        assert response.json()["deleted_count"] == 2
        assert [s for s in statements if "FROM books" in s] == []

    async def test_delete_highlights_book_not_found(self, client: AsyncClient) -> None:
        """Test deletion of highlights for non-existent book."""
        payload = {"highlight_ids": [1, 2, 3]}
        response = await client.request("DELETE", "/api/v1/books/99999/highlight", json=payload)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        data = response.json()
        assert "not found" in data["message"].lower()

    async def test_delete_highlights_empty_list(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        """Test deletion with empty highlight list."""
        payload = {"highlight_ids": []}
        response = await client.request(
            "DELETE", f"/api/v1/books/{test_book.id}/highlight", json=payload
        )

        # Should fail validation because of min_length=1
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT


class TestHighlightPushWithDeletedHighlights:
    """Test suite for a highlight Push with deleted highlights."""

    async def test_a_duplicate_of_a_deleted_highlight_is_not_recreated(
        self, plugin_client: AsyncClient, db_session: AsyncSession, storage_dir: Path
    ) -> None:
        """Test that a Push does not recreate deleted highlights."""
        # Create book with deleted highlight and matching ereader_book_id
        book = await create_test_book(
            db_session=db_session,
            user_id=DEFAULT_USER_ID,
            title="Test Book",
            authors="Test Author",
            isbn="1234567890",
            ereader_book_id="test-client-book-id",
        )
        await attach_minimal_epub(db_session, book, storage_dir)
        await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=DEFAULT_USER_ID,
            text="Deleted Highlight",
            datetime_str="2024-01-15 14:30:22",
            deleted_at=datetime.now(UTC),
        )

        # Try to push the same highlight again
        payload = {
            "ereader_book_id": "test-client-book-id",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Deleted Highlight",
                    "datetime": "2024-01-15 14:30:22",
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["highlights_created"] == 0
        assert data["highlights_duplicate"] == 1  # A Duplicate of the deleted highlight

        # Verify no new highlight was created (still only one, the deleted one)
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        highlights = result.scalars().all()
        assert len(highlights) == 1
        assert highlights[0].deleted_at is not None

    async def test_push_creates_new_highlights_beside_a_duplicate_of_a_deleted_one(
        self, plugin_client: AsyncClient, db_session: AsyncSession, storage_dir: Path
    ) -> None:
        """Test that a Push creates new highlights but not a Duplicate of a deleted one."""
        # This test needs specific book without ISBN to test matching by title and authors
        book = await create_test_book(
            db_session=db_session,
            user_id=DEFAULT_USER_ID,
            title="Test Book",
            authors="Test Author",
            ereader_book_id="test-client-book-id-2",
        )
        await attach_minimal_epub(db_session, book, storage_dir)

        await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=DEFAULT_USER_ID,
            text="Deleted Highlight",
            datetime_str="2024-01-15 14:30:22",
            deleted_at=datetime.now(UTC),
        )

        # Push the deleted highlight and a new one
        payload = {
            "ereader_book_id": "test-client-book-id-2",
            "highlights": [
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "Deleted Highlight",  # A Duplicate
                    "datetime": "2024-01-15 14:30:22",
                },
                {
                    "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                    "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                    "text": "New Highlight",  # Should be created
                    "datetime": "2024-01-15 15:00:00",
                },
            ],
        }

        response = await plugin_client.post("/api/v1/highlights/push", json=payload)

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["highlights_created"] == 1
        assert data["highlights_duplicate"] == 1

        # Verify we have 2 highlights: 1 deleted, 1 active
        result = await db_session.execute(select(models.Highlight).filter_by(book_id=book.id))
        all_highlights = result.scalars().all()
        assert len(all_highlights) == 2

        active_highlights = [h for h in all_highlights if h.deleted_at is None]
        deleted_highlights = [h for h in all_highlights if h.deleted_at is not None]

        assert len(active_highlights) == 1
        assert active_highlights[0].text == "New Highlight"
        assert len(deleted_highlights) == 1
        assert deleted_highlights[0].text == "Deleted Highlight"


class TestGetBookDetails:
    """Test suite for GET /books/:id endpoint: deleted highlights are filtered out."""

    async def test_get_book_details_excludes_deleted_highlights(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter: BookWithChapter,
    ) -> None:
        """Test that book details endpoint excludes deleted highlights."""
        book, chapter = book_with_chapter

        # Add active and deleted highlights to the chapter
        await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=DEFAULT_USER_ID,
            chapter_id=chapter.id,
            text="Active Highlight",
            datetime_str="2024-01-15 14:30:22",
        )
        await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=DEFAULT_USER_ID,
            chapter_id=chapter.id,
            text="Deleted Highlight",
            datetime_str="2024-01-15 15:00:00",
            deleted_at=datetime.now(UTC),
        )

        response = await client.get(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        # Verify only active highlight is returned
        assert len(data["chapters"]) == 1
        assert len(data["chapters"][0]["highlights"]) == 1
        assert data["chapters"][0]["highlights"][0]["text"] == "Active Highlight"

    async def test_get_book_details_includes_tags(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter: BookWithChapter,
    ) -> None:
        """Test that book details endpoint includes the tags of each highlight."""
        book, chapter = book_with_chapter

        highlight = await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=DEFAULT_USER_ID,
            chapter_id=chapter.id,
            text="Test Highlight",
            datetime_str="2024-01-15 14:30:22",
        )

        # Create tags for the book
        tag1 = models.Tag(book_id=book.id, user_id=DEFAULT_USER_ID, name="Important")
        tag2 = models.Tag(book_id=book.id, user_id=DEFAULT_USER_ID, name="Review")
        db_session.add_all([tag1, tag2])
        await db_session.commit()
        await db_session.refresh(tag1)
        await db_session.refresh(tag2)

        # Add the tags to the highlight
        highlight.tags.append(tag1)
        highlight.tags.append(tag2)
        await db_session.commit()

        response = await client.get(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        # Verify the tags are returned
        assert len(data["chapters"]) == 1
        assert len(data["chapters"][0]["highlights"]) == 1

        highlight_data = data["chapters"][0]["highlights"][0]
        assert "page" not in highlight_data
        assert "tags" in highlight_data
        assert len(highlight_data["tags"]) == 2

        tag_names = [tag["name"] for tag in highlight_data["tags"]]
        assert "Important" in tag_names
        assert "Review" in tag_names

    async def test_get_book_details_includes_note_only_tag(
        self,
        client: AsyncClient,
        test_book: models.Book,
    ) -> None:
        """A tag linked only to a note (never to a highlight) must still appear
        in the book-level tag list that feeds the tag-input dropdown."""
        tag_resp = await client.post(
            f"/api/v1/books/{test_book.id}/tag",
            json={"name": "note-only"},
        )
        assert tag_resp.status_code in (200, 201), tag_resp.text
        tag_id = tag_resp.json()["id"]

        await client.post(
            "/api/v1/notes",
            json={"title": "Concept", "book_id": test_book.id, "tag_ids": [tag_id]},
        )

        response = await client.get(f"/api/v1/books/{test_book.id}")
        assert response.status_code == status.HTTP_200_OK
        assert tag_id in [tag["id"] for tag in response.json()["tags"]]

    async def test_book_details_report_progress_at_the_latest_reading_sessions_stop(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter: BookWithChapter,
    ) -> None:
        """Progress is the latest session's Stop as a share of the book's length."""
        book, _chapter = book_with_chapter
        book.total_characters = CharacterOffset(4000)
        await db_session.commit()
        for day, stop in ((14, 3500), (15, 3000)):
            await create_test_reading_session(
                db_session,
                book,
                DEFAULT_USER_ID,
                datetime(2024, 1, day, 14, tzinfo=UTC),
                stop_offset=stop,
            )

        response = await client.get(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["latest_reading_offset"] == 3000
        assert data["progress_percent"] == 75

    async def test_book_details_report_no_latest_reading_offset_before_any_reading_session(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter: BookWithChapter,
    ) -> None:
        book, _ = book_with_chapter
        book.total_characters = CharacterOffset(4000)
        await db_session.commit()

        response = await client.get(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["latest_reading_offset"] is None
        assert data["progress_percent"] is None

    async def test_book_details_report_where_each_chapter_starts(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter: BookWithChapter,
    ) -> None:
        book, chapter = book_with_chapter
        chapter.chapter_number = 1
        chapter.start_offset = CharacterOffset(250)
        chapter.end_offset = CharacterOffset(900)
        await db_session.commit()
        later = CharacterRange(CharacterOffset(900), CharacterOffset(950))
        await create_test_chapter(db_session, book, "Later", chapter_number=2, offsets=later)

        response = await client.get(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert [c["start_offset"] for c in data["chapters"]] == [250, 900]


class TestGetBooksWithFlashcardFilter:
    @pytest.fixture
    async def books_with_flashcards(self, db_session: AsyncSession) -> None:
        """Create test books: one with flashcards, one without."""
        book_with = await create_test_book(
            db_session=db_session,
            user_id=DEFAULT_USER_ID,
            title="Book with Flashcards",
            authors="Author 1",
        )
        await create_test_book(
            db_session=db_session,
            user_id=DEFAULT_USER_ID,
            title="Book without Flashcards",
            authors="Author 2",
        )

        # Add flashcard to first book
        flashcard = models.Flashcard(
            user_id=DEFAULT_USER_ID,
            book_id=book_with.id,
            question="Test question?",
            answer="Test answer",
        )
        db_session.add(flashcard)
        await db_session.commit()

    async def test_get_books_without_filter_returns_all(
        self, client: AsyncClient, books_with_flashcards: None
    ) -> None:
        """Test that without filter, all books are returned."""
        response = await client.get("/api/v1/books/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["total"] == 2
        assert len(data["items"]) == 2

    async def test_get_books_with_flashcard_filter_returns_only_books_with_flashcards(
        self, client: AsyncClient, books_with_flashcards: None
    ) -> None:
        """Test that only_with_flashcards=true returns only books with flashcards."""
        response = await client.get("/api/v1/books/?only_with_flashcards=true")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["total"] == 1
        assert len(data["items"]) == 1
        assert data["items"][0]["title"] == "Book with Flashcards"
        assert data["items"][0]["flashcard_count"] == 1

    async def test_get_book_details_includes_book_flashcards(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        book_with_chapter: BookWithChapter,
    ) -> None:
        """Test that book details endpoint includes book-level flashcards."""
        book, chapter = book_with_chapter

        # Create a book-level flashcard (not associated with any highlight)
        flashcard = models.Flashcard(
            user_id=DEFAULT_USER_ID,
            book_id=book.id,
            question="What is the main theme?",
            answer="The main theme is resilience.",
        )
        db_session.add(flashcard)

        # Also create a highlight-based flashcard to ensure it's NOT included in book_flashcards
        highlight = await create_test_highlight(
            db_session=db_session,
            book=book,
            user_id=DEFAULT_USER_ID,
            chapter_id=chapter.id,
            text="Important passage",
            datetime_str="2024-01-01 12:00:00",
        )
        highlight_flashcard = models.Flashcard(
            user_id=DEFAULT_USER_ID,
            book_id=book.id,
            highlight_id=highlight.id,
            question="What does this highlight mean?",
            answer="It means something important.",
        )
        db_session.add(highlight_flashcard)
        await db_session.commit()

        response = await client.get(f"/api/v1/books/{book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        # Verify book_flashcards field exists and contains only book-level flashcards
        assert "book_flashcards" in data, "book_flashcards field is missing from response"
        assert len(data["book_flashcards"]) == 1
        book_fc = data["book_flashcards"][0]
        assert book_fc["question"] == "What is the main theme?"
        assert book_fc["answer"] == "The main theme is resilience."
        assert book_fc["book_id"] == book.id
        assert book_fc["highlight_id"] is None

        # Verify the highlight flashcard is in the chapter's highlights, not in book_flashcards
        assert len(data["chapters"]) == 1
        assert len(data["chapters"][0]["highlights"]) == 1
        assert len(data["chapters"][0]["highlights"][0]["flashcards"]) == 1
        highlight_fc = data["chapters"][0]["highlights"][0]["flashcards"][0]
        assert highlight_fc["question"] == "What does this highlight mean?"


class TestReadingStage:
    """Test suite for PUT /books/{book_id}/reading-stage endpoint."""

    async def test_reading_stage_defaults_to_null(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        response = await client.get(f"/api/v1/books/{test_book.id}")
        assert response.status_code == status.HTTP_200_OK
        assert response.json()["reading_stage"] is None

    @pytest.mark.parametrize(
        "stage",
        ["to_read", "skimming", "reading", "finished", "reflected", "did_not_finish"],
    )
    async def test_set_reading_stage(
        self, client: AsyncClient, test_book: models.Book, stage: str
    ) -> None:
        response = await client.put(
            f"/api/v1/books/{test_book.id}/reading-stage",
            json={"reading_stage": stage},
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT

        details = await client.get(f"/api/v1/books/{test_book.id}")
        assert details.json()["reading_stage"] == stage

    async def test_clear_reading_stage(self, client: AsyncClient, test_book: models.Book) -> None:
        await client.put(
            f"/api/v1/books/{test_book.id}/reading-stage",
            json={"reading_stage": "finished"},
        )
        response = await client.put(
            f"/api/v1/books/{test_book.id}/reading-stage",
            json={"reading_stage": None},
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT

        details = await client.get(f"/api/v1/books/{test_book.id}")
        assert details.json()["reading_stage"] is None

    async def test_invalid_reading_stage_rejected(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        response = await client.put(
            f"/api/v1/books/{test_book.id}/reading-stage",
            json={"reading_stage": "not-a-stage"},
        )
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_reading_stage_book_not_found(self, client: AsyncClient) -> None:
        response = await client.put(
            "/api/v1/books/99999/reading-stage",
            json={"reading_stage": "reading"},
        )
        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestUpdateBook:
    """Test suite for PATCH /books/{book_id}."""

    async def test_set_description(self, client: AsyncClient, test_book: models.Book) -> None:
        response = await client.patch(
            f"/api/v1/books/{test_book.id}",
            json={"description": "A **quiet** book about attention."},
        )
        assert response.status_code == status.HTTP_204_NO_CONTENT

        details = await client.get(f"/api/v1/books/{test_book.id}")
        assert details.json()["description"] == "A **quiet** book about attention."

    async def test_clear_description(self, client: AsyncClient, test_book: models.Book) -> None:
        await client.patch(f"/api/v1/books/{test_book.id}", json={"description": "Something"})

        response = await client.patch(f"/api/v1/books/{test_book.id}", json={"description": None})

        assert response.status_code == status.HTTP_204_NO_CONTENT
        details = await client.get(f"/api/v1/books/{test_book.id}")
        assert details.json()["description"] is None

    async def test_blank_description_stored_as_null(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        """An emptied text field means "no description", not a book with a blank one."""
        await client.patch(f"/api/v1/books/{test_book.id}", json={"description": "Something"})

        await client.patch(f"/api/v1/books/{test_book.id}", json={"description": "   \n  "})

        details = await client.get(f"/api/v1/books/{test_book.id}")
        assert details.json()["description"] is None

    async def test_omitted_field_leaves_book_untouched(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        """PATCH means partial: a key the client never sent must not be cleared."""
        await client.patch(f"/api/v1/books/{test_book.id}", json={"description": "Kept"})

        response = await client.patch(f"/api/v1/books/{test_book.id}", json={})

        assert response.status_code == status.HTTP_204_NO_CONTENT
        details = await client.get(f"/api/v1/books/{test_book.id}")
        assert details.json()["description"] == "Kept"
        assert details.json()["title"] == test_book.title

    async def test_description_over_limit_rejected(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        response = await client.patch(
            f"/api/v1/books/{test_book.id}",
            json={"description": "x" * 5001},
        )
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_unknown_key_rejected(self, client: AsyncClient, test_book: models.Book) -> None:
        """An unrecognised key must 422, not silently no-op with a 204.

        This endpoint's contract is defined by which keys are present in the
        body (`model_fields_set`); a field it doesn't know about — like
        `title`, not yet supported here — would otherwise parse to an empty
        `model_fields_set` and the client would get a false-positive 204.
        """
        response = await client.patch(
            f"/api/v1/books/{test_book.id}",
            json={"title": "New title"},
        )
        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT

    async def test_update_book_not_found(self, client: AsyncClient) -> None:
        response = await client.patch("/api/v1/books/99999", json={"description": "Nope"})
        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_cannot_edit_another_users_book(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """A stranger's book is invisible, so editing it is a 404, not a 403."""
        stranger = models.User(email="stranger-description@test.com")
        db_session.add(stranger)
        await db_session.commit()
        await db_session.refresh(stranger)
        theirs = await create_test_book(
            db_session, user_id=stranger.id, title="Theirs", description="Their description"
        )

        response = await client.patch(
            f"/api/v1/books/{theirs.id}", json={"description": "Mine now"}
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        await db_session.refresh(theirs)
        assert theirs.description == "Their description"


SWITCH = "review_at_session_start"


class TestSessionStartReviewSwitch:
    """Test suite for the per-book Session-Start Review switch."""

    async def test_switch_defaults_to_off_for_an_uploaded_book(
        self, client: AsyncClient, epub_bytes: bytes, storage_dir: Path
    ) -> None:
        uploaded = await upload(client, epub_bytes)
        assert uploaded.status_code == status.HTTP_201_CREATED, uploaded.text

        details = (await client.get(f"/api/v1/books/{uploaded.json()['id']}")).json()
        assert details[SWITCH] is False

    async def test_switch_turns_on_and_off(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        response = await client.patch(f"/api/v1/books/{test_book.id}", json={SWITCH: True})
        assert response.status_code == status.HTTP_204_NO_CONTENT
        details = (await client.get(f"/api/v1/books/{test_book.id}")).json()
        assert details[SWITCH] is True

        await client.patch(f"/api/v1/books/{test_book.id}", json={SWITCH: False})

        details = (await client.get(f"/api/v1/books/{test_book.id}")).json()
        assert details[SWITCH] is False

    async def test_null_switch_rejected(self, client: AsyncClient, test_book: models.Book) -> None:
        await client.patch(f"/api/v1/books/{test_book.id}", json={SWITCH: True})

        response = await client.patch(f"/api/v1/books/{test_book.id}", json={SWITCH: None})

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        details = (await client.get(f"/api/v1/books/{test_book.id}")).json()
        assert details[SWITCH] is True

    async def test_removed_auto_generate_switch_rejected(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        response = await client.patch(
            f"/api/v1/books/{test_book.id}", json={"auto_generate_flashcards": True}
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        details = (await client.get(f"/api/v1/books/{test_book.id}")).json()
        assert "auto_generate_flashcards" not in details

    async def test_cannot_switch_another_users_book(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        other_user: models.User,
    ) -> None:
        theirs = await create_test_book(db_session, user_id=other_user.id, title="Theirs")

        response = await client.patch(f"/api/v1/books/{theirs.id}", json={SWITCH: True})

        assert response.status_code == status.HTTP_404_NOT_FOUND
        await db_session.refresh(theirs)
        assert theirs.review_at_session_start is False

    async def test_flashcards_of_a_book_with_the_switch_off_stay_due(
        self, client: AsyncClient, test_book: models.Book, test_flashcard: models.Flashcard
    ) -> None:
        for params in ({}, {"book_id": test_book.id}):
            response = await client.get("/api/v1/flashcards/due", params=params)
            assert response.status_code == status.HTTP_200_OK
            assert [item["id"] for item in response.json()["items"]] == [test_flashcard.id]


class TestBookRating:
    """Test suite for setting a Book Rating through PATCH /books/{book_id}."""

    async def _rating(self, client: AsyncClient, book_id: int) -> float | None:
        return (await client.get(f"/api/v1/books/{book_id}")).json()["rating"]

    @pytest.mark.parametrize("rating", [0.5, 3.5, 5])
    async def test_set_rating_shows_in_the_book_and_both_lists(
        self, client: AsyncClient, test_book: models.Book, rating: float
    ) -> None:
        assert await self._rating(client, test_book.id) is None

        response = await client.patch(f"/api/v1/books/{test_book.id}", json={"rating": rating})

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert await self._rating(client, test_book.id) == rating
        await client.post(f"/api/v1/books/{test_book.id}/viewed")
        for path in ("/api/v1/books/", "/api/v1/books/recent"):
            items = (await client.get(path)).json()["items"]
            assert [item["rating"] for item in items] == [rating]

    async def test_null_clears_the_rating_and_an_omitted_one_keeps_it(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        await client.patch(f"/api/v1/books/{test_book.id}", json={"rating": 4.5})

        await client.patch(f"/api/v1/books/{test_book.id}", json={"description": "Changed"})
        assert await self._rating(client, test_book.id) == 4.5

        response = await client.patch(f"/api/v1/books/{test_book.id}", json={"rating": None})
        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert await self._rating(client, test_book.id) is None

    async def test_changing_the_reading_stage_keeps_the_rating(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        await client.patch(f"/api/v1/books/{test_book.id}", json={"rating": 2})

        await client.put(
            f"/api/v1/books/{test_book.id}/reading-stage", json={"reading_stage": "did_not_finish"}
        )

        assert await self._rating(client, test_book.id) == 2

    @pytest.mark.parametrize("rating", [0, -1, 5.5, 3.2])
    async def test_rating_off_the_scale_rejected(
        self, client: AsyncClient, test_book: models.Book, rating: float
    ) -> None:
        await client.patch(f"/api/v1/books/{test_book.id}", json={"rating": 3})

        response = await client.patch(f"/api/v1/books/{test_book.id}", json={"rating": rating})

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        assert await self._rating(client, test_book.id) == 3

    async def test_cannot_rate_another_users_book(
        self, client: AsyncClient, db_session: AsyncSession, other_user: models.User
    ) -> None:
        theirs = await create_test_book(db_session, user_id=other_user.id, title="Theirs")

        response = await client.patch(f"/api/v1/books/{theirs.id}", json={"rating": 1})

        assert response.status_code == status.HTTP_404_NOT_FOUND
        await db_session.refresh(theirs)
        assert theirs.rating is None


def parse_stamp(value: object) -> datetime:
    """Read a timestamp off a response, as UTC.

    SQLite hands back what Postgres would mark as UTC without the offset, so the
    naive case is the test backend rather than a real timezone-less value.
    """
    parsed = datetime.fromisoformat(str(value))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


class TestBookLastSynced:
    """A book's ``last_synced`` records that a device successfully sent its data."""

    async def _list_row(self, client: AsyncClient, ereader_book_id: str) -> dict[str, object]:
        """Read one book back off the library list, where the stamp is exposed."""
        response = await client.get("/api/v1/books/")
        assert response.status_code == status.HTTP_200_OK
        rows = [
            row for row in response.json()["items"] if row["ereader_book_id"] == ereader_book_id
        ]
        assert len(rows) == 1
        return rows[0]

    async def test_created_book_has_never_synced(
        self, client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        """Creating a book is not a sync: nothing has been sent for it yet."""
        await create_book({"ereader_book_id": "never-synced", "title": "Never Synced"})

        row = await self._list_row(client, "never-synced")

        assert row["last_synced"] is None

    async def test_highlight_push_stamps_last_synced(
        self,
        client: AsyncClient,
        plugin_client: AsyncClient,
        create_book: CreateBookFunc,
    ) -> None:
        """A successful highlight Push records when the device sent it."""
        await create_book({"ereader_book_id": "synced-book", "title": "Synced Book"})

        pushed = await plugin_client.post(
            "/api/v1/highlights/push",
            json={
                "ereader_book_id": "synced-book",
                "highlights": [
                    {
                        "start_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().0",
                        "end_xpoint": "/body/DocFragment[1]/body/div/p[1]/text().10",
                        "text": "A passage worth keeping",
                        "datetime": "2024-01-15 10:30:00",
                    }
                ],
            },
        )
        assert pushed.json()["highlights_created"] == 1

        row = await self._list_row(client, "synced-book")

        assert row["last_synced"] is not None
        stamped = parse_stamp(row["last_synced"])
        assert (datetime.now(UTC) - stamped).total_seconds() < 60

    async def test_reading_session_push_stamps_last_synced(
        self,
        client: AsyncClient,
        plugin_client: AsyncClient,
        create_book: CreateBookFunc,
    ) -> None:
        """A Push of only reading sessions stamps last_synced too."""
        await create_book({"ereader_book_id": "session-book", "title": "Session Book"})

        pushed = await plugin_client.post(
            "/api/v1/reading_sessions/push",
            json={
                "ereader_book_id": "session-book",
                "reading_sessions": [
                    {
                        "start_time": "2024-01-15T10:00:00Z",
                        "end_time": "2024-01-15T11:00:00Z",
                        "device_id": "kobo-1",
                        "page_views": [page_view(CH1_P1, PLACEABLE_END)],
                    }
                ],
            },
        )
        assert pushed.json()["created_count"] == 1

        row = await self._list_row(client, "session-book")

        assert row["last_synced"] is not None

    async def test_stamp_is_server_time_not_device_time(
        self,
        client: AsyncClient,
        plugin_client: AsyncClient,
        create_book: CreateBookFunc,
    ) -> None:
        """A device with a wrong clock cannot dictate where the book sorts."""
        await create_book({"ereader_book_id": "clock-skew", "title": "Clock Skew"})

        pushed = await plugin_client.post(
            "/api/v1/reading_sessions/push",
            json={
                "ereader_book_id": "clock-skew",
                "reading_sessions": [
                    {
                        "start_time": "2011-03-01T10:00:00Z",
                        "end_time": "2011-03-01T11:00:00Z",
                        "device_id": "kobo-1",
                        "page_views": [page_view(CH1_P1, PLACEABLE_END)],
                    }
                ],
            },
        )
        assert pushed.json()["created_count"] == 1

        row = await self._list_row(client, "clock-skew")

        stamped = parse_stamp(row["last_synced"])
        assert stamped.year == datetime.now(UTC).year


STAMPS = (
    datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
    datetime(2026, 6, 1, 12, 0, tzinfo=UTC),
    datetime(2026, 8, 1, 12, 0, tzinfo=UTC),
)


class TestRecentBooks:
    """The GET /books/recent list behind the landing page's carousel."""

    async def _book(
        self,
        db_session: AsyncSession,
        title: str,
        user_id: int,
        last_active: datetime | None = None,
    ) -> models.Book:
        """Create a book last viewed or synced at a chosen time."""
        book = await create_test_book(db_session=db_session, user_id=user_id, title=title)
        book.last_active = last_active
        await db_session.commit()
        return book

    async def _view(self, client: AsyncClient, book: models.Book) -> None:
        """Open a book's page, which stamps it as viewed."""
        response = await client.get(f"/api/v1/books/{book.id}")
        assert response.status_code == status.HTTP_200_OK

    async def _recent_titles(self, client: AsyncClient, limit: int = 10) -> list[str]:
        response = await client.get("/api/v1/books/recent", params={"limit": limit})
        assert response.status_code == status.HTTP_200_OK
        return [item["title"] for item in response.json()["items"]]

    async def test_orders_views_and_syncs_on_one_timeline(
        self, client: AsyncClient, plugin_client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        """One row: a sync and a view compete on the same timeline."""
        await create_book({"ereader_book_id": "middle", "title": "Synced second"})
        newest = await create_book({"ereader_book_id": "newest", "title": "Viewed last"})
        oldest = await create_book({"ereader_book_id": "oldest", "title": "Viewed first"})

        await self._view(client, oldest)
        await push_highlights(plugin_client, "middle")
        await self._view(client, newest)

        assert await self._recent_titles(client) == ["Viewed last", "Synced second", "Viewed first"]

    async def test_a_book_viewed_then_synced_appears_once_at_its_sync(
        self, client: AsyncClient, plugin_client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        both = await create_book({"ereader_book_id": "both", "title": "Both"})
        other = await create_book({"ereader_book_id": "other", "title": "Other"})

        await self._view(client, both)
        await self._view(client, other)
        await push_highlights(plugin_client, "both")

        assert await self._recent_titles(client) == ["Both", "Other"]

    async def test_a_book_synced_then_viewed_appears_once_at_its_view(
        self, client: AsyncClient, plugin_client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        both = await create_book({"ereader_book_id": "both", "title": "Both"})
        other = await create_book({"ereader_book_id": "other", "title": "Other"})

        await push_highlights(plugin_client, "both")
        await self._view(client, other)
        await self._view(client, both)

        assert await self._recent_titles(client) == ["Both", "Other"]

    async def test_changing_a_books_settings_keeps_its_place(
        self, client: AsyncClient, create_book: CreateBookFunc
    ) -> None:
        """Saving a book for another reason carries its recency along."""
        older = await create_book({"title": "Older"})
        newer = await create_book({"title": "Newer"})
        await self._view(client, older)
        await self._view(client, newer)

        response = await client.patch(
            f"/api/v1/books/{older.id}", json={"review_at_session_start": True}
        )

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert await self._recent_titles(client) == ["Newer", "Older"]

    async def test_omits_books_neither_opened_nor_synced(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """A book nothing has happened to has nothing to say here."""
        await self._book(db_session, "Active", DEFAULT_USER_ID, last_active=STAMPS[0])
        await self._book(db_session, "Untouched", DEFAULT_USER_ID)

        assert await self._recent_titles(client) == ["Active"]

    async def test_limit_caps_the_list(self, client: AsyncClient, db_session: AsyncSession) -> None:
        """The carousel asks for a handful, not the whole library."""
        for index, stamp in enumerate(STAMPS):
            await self._book(db_session, f"Book {index}", DEFAULT_USER_ID, last_active=stamp)

        assert await self._recent_titles(client, limit=2) == ["Book 2", "Book 1"]

    async def test_never_returns_another_users_books(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """A stranger's reading must not surface on this user's page."""
        stranger = models.User(email="stranger@test.com")
        db_session.add(stranger)
        await db_session.commit()
        await db_session.refresh(stranger)
        await self._book(db_session, "Theirs", stranger.id, last_active=STAMPS[2])
        await self._book(db_session, "Mine", DEFAULT_USER_ID, last_active=STAMPS[0])

        assert await self._recent_titles(client) == ["Mine"]

    async def test_includes_both_stamps(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        """The row carries when the book was last viewed and last synced."""
        book = await self._book(db_session, "Stamped", DEFAULT_USER_ID, last_active=STAMPS[1])
        book.last_viewed = STAMPS[0]
        book.last_synced = STAMPS[1]
        await db_session.commit()

        response = await client.get("/api/v1/books/recent")

        item = response.json()["items"][0]
        assert parse_stamp(item["last_viewed"]) == STAMPS[0]
        assert parse_stamp(item["last_synced"]) == STAMPS[1]


class TestBookCounts:
    """The counts the library cards render, on the list and on the details view."""

    async def _add_note(
        self, client: AsyncClient, book_id: int, title: str, kind: str | None = None
    ) -> None:
        payload: dict[str, object] = {"title": title, "book_id": book_id}
        if kind is not None:
            payload["kind"] = kind
        response = await client.post("/api/v1/notes", json=payload)
        assert response.status_code == status.HTTP_201_CREATED

    async def test_note_count_skips_gists_and_keeps_notes_without_a_kind(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        await self._add_note(client, test_book.id, "Raskolnikov", kind="character")
        await self._add_note(client, test_book.id, "No kind")
        await self._add_note(client, test_book.id, "Chapter 1 in brief", kind="gist")

        response = await client.get("/api/v1/books/")

        assert response.status_code == status.HTTP_200_OK
        assert response.json()["items"][0]["note_count"] == 2

    async def test_note_count_is_zero_without_notes(
        self, client: AsyncClient, test_book: models.Book
    ) -> None:
        response = await client.get("/api/v1/books/")

        assert response.json()["items"][0]["note_count"] == 0

    async def test_note_count_ignores_another_users_notes(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_user: models.User,
    ) -> None:
        stranger = models.User(email="stranger@example.com", hashed_password="x")
        db_session.add(stranger)
        await db_session.commit()
        note = models.Note(user_id=stranger.id, title="Not mine", kind="concept")
        note.books.append(test_book)
        db_session.add(note)
        await db_session.commit()

        response = await client.get("/api/v1/books/")

        assert response.json()["items"][0]["note_count"] == 0

    async def test_details_highlight_count_includes_chapterless_highlights(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_chapter: models.Chapter,
        test_user: models.User,
    ) -> None:
        """The chapter tree drops highlights with no chapter; the count must not."""
        await create_test_highlight(
            db_session,
            test_book,
            test_user.id,
            "In a chapter",
            "2024-01-01 10:00:00",
            chapter_id=test_chapter.id,
        )
        await create_test_highlight(
            db_session, test_book, test_user.id, "No chapter", "2024-01-01 11:00:00"
        )

        response = await client.get(f"/api/v1/books/{test_book.id}")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["highlight_count"] == 2
        in_tree = sum(len(chapter["highlights"]) for chapter in data["chapters"])
        assert in_tree == 1

    async def test_details_highlight_count_skips_deleted_highlights(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        test_user: models.User,
    ) -> None:
        await create_test_highlight(
            db_session, test_book, test_user.id, "Live", "2024-01-01 10:00:00"
        )
        await create_test_highlight(
            db_session,
            test_book,
            test_user.id,
            "Gone",
            "2024-01-01 11:00:00",
            deleted_at=datetime(2024, 2, 1, tzinfo=UTC),
        )

        response = await client.get(f"/api/v1/books/{test_book.id}")

        assert response.json()["highlight_count"] == 1


class TestLibraryFilterAndSort:
    """Filtering the library list by reading stage, and ordering it."""

    @pytest.fixture
    async def library(self, db_session: AsyncSession) -> None:
        """Four books whose order differs under every sort field."""
        rows = [
            ("banana", "Zola", "reading", 3, 1),
            ("Apple", None, "to_read", 1, None),
            ("Cherry", "adams", "skimming", 2, 3),
            ("Damson", "Brontë", None, 4, 2),
        ]
        for title, authors, stage, added_day, active_day in rows:
            book = await create_test_book(
                db_session=db_session, user_id=DEFAULT_USER_ID, title=title, authors=authors
            )
            book.reading_stage = stage
            book.created_at = datetime(2024, 1, added_day, tzinfo=UTC)
            if active_day is not None:
                book.last_active = datetime(2024, 2, active_day, tzinfo=UTC)
        await db_session.commit()

    async def _titles(self, client: AsyncClient, query: str) -> list[str]:
        response = await client.get(f"/api/v1/books/?{query}")
        assert response.status_code == status.HTTP_200_OK
        return [book["title"] for book in response.json()["items"]]

    @pytest.mark.parametrize(
        ("query", "titles"),
        [
            ("reading_stage=reading", ["banana"]),
            ("reading_stage=reading&reading_stage=skimming", ["banana", "Cherry"]),
            ("reading_stage=no_stage", ["Damson"]),
            ("reading_stage=no_stage&reading_stage=to_read", ["Apple", "Damson"]),
            ("reading_stage=reading&reading_stage=skimming&search=cherry", ["Cherry"]),
            ("reading_stage=reflected", []),
        ],
    )
    async def test_filters_by_reading_stage(
        self, client: AsyncClient, library: None, query: str, titles: list[str]
    ) -> None:
        response = await client.get(f"/api/v1/books/?{query}")

        assert response.status_code == status.HTTP_200_OK
        assert [book["title"] for book in response.json()["items"]] == titles
        assert response.json()["total"] == len(titles)

    @pytest.mark.parametrize(
        ("query", "titles"),
        [
            ("", ["Apple", "banana", "Cherry", "Damson"]),
            ("sort=title&order=desc", ["Damson", "Cherry", "banana", "Apple"]),
            ("sort=author", ["Cherry", "Damson", "banana", "Apple"]),
            ("sort=author&order=desc", ["banana", "Damson", "Cherry", "Apple"]),
            ("sort=date_added", ["Apple", "Cherry", "banana", "Damson"]),
            ("sort=date_added&order=desc", ["Damson", "banana", "Cherry", "Apple"]),
            ("sort=recent_activity", ["banana", "Damson", "Cherry", "Apple"]),
            ("sort=recent_activity&order=desc", ["Cherry", "Damson", "banana", "Apple"]),
        ],
    )
    async def test_sorts_with_missing_values_last(
        self, client: AsyncClient, library: None, query: str, titles: list[str]
    ) -> None:
        assert await self._titles(client, query) == titles

    async def test_pages_continue_the_sort_through_ties(
        self, client: AsyncClient, db_session: AsyncSession
    ) -> None:
        for title in ("C", "A", "D", "B"):
            await create_test_book(
                db_session=db_session, user_id=DEFAULT_USER_ID, title=title, authors="Same"
            )

        first = await self._titles(client, "sort=author&order=desc&limit=2")
        second = await self._titles(client, "sort=author&order=desc&limit=2&offset=2")

        assert first + second == ["A", "B", "C", "D"]

    async def test_no_stage_filter_never_returns_another_users_books(
        self,
        client: AsyncClient,
        db_session: AsyncSession,
        test_book: models.Book,
        other_user: models.User,
    ) -> None:
        await create_test_book(db_session=db_session, user_id=other_user.id, title="Not mine")

        titles = await self._titles(client, "reading_stage=no_stage&reading_stage=reading")

        assert titles == [test_book.title]

    @pytest.mark.parametrize("query", ["reading_stage=shelved", "sort=isbn", "order=sideways"])
    async def test_unknown_values_are_rejected(self, client: AsyncClient, query: str) -> None:
        response = await client.get(f"/api/v1/books/?{query}")

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
