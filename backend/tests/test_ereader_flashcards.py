"""Tests for the KOReader plugin's flashcard review endpoints."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import status
from httpx import AsyncClient, Response
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.time import as_aware
from tests.conftest import (
    at,
    create_test_book,
    create_test_chapter,
    create_test_flashcard,
    readers_now,
    record_review,
)

pytestmark = pytest.mark.usefixtures("unfuzzed_scheduler")

EREADER_BOOK_ID = "device-book"
T = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
NOW = T + timedelta(days=10)


@pytest.fixture
async def device_book(db_session: AsyncSession, test_user: models.User) -> models.Book:
    return await create_test_book(
        db_session, test_user.id, "Device Book", ereader_book_id=EREADER_BOOK_ID
    )


async def fetch(plugin_client: AsyncClient, ereader_book_id: str = EREADER_BOOK_ID) -> Response:
    with readers_now(NOW):
        return await plugin_client.get(f"/api/v1/ereader/books/{ereader_book_id}/flashcards")


async def fetched(plugin_client: AsyncClient) -> dict[str, Any]:
    response = await fetch(plugin_client)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def push(plugin_client: AsyncClient, *entries: dict[str, object]) -> dict[str, int]:
    response = await plugin_client.post(
        "/api/v1/ereader/flashcard_reviews", json={"reviews": list(entries)}
    )
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


def rating(flashcard: models.Flashcard, value: str, at: datetime) -> dict[str, object]:
    return {"flashcard_id": flashcard.id, "rating": value, "reviewed_at": at.isoformat()}


def suspend(flashcard: models.Flashcard) -> dict[str, object]:
    return {"flashcard_id": flashcard.id, "action": "suspend"}


async def stored(db_session: AsyncSession, flashcard: models.Flashcard) -> models.Flashcard:
    row = await db_session.get(models.Flashcard, flashcard.id, populate_existing=True)
    assert row is not None
    return row


async def review_count(db_session: AsyncSession, flashcard: models.Flashcard) -> int:
    count = await db_session.scalar(
        select(func.count(models.FlashcardReview.id)).where(
            models.FlashcardReview.flashcard_id == flashcard.id
        )
    )
    return count or 0


async def due_of(db_session: AsyncSession, flashcard: models.Flashcard) -> datetime:
    due = (await stored(db_session, flashcard)).due
    assert due is not None
    return as_aware(due)


class TestFetchFlashcards:
    async def test_due_flashcards_come_first_then_flashcards_not_yet_due_soonest_first_then_new_ones(
        self,
        client: AsyncClient,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        device_book: models.Book,
        test_book: models.Book,
    ) -> None:
        chapter_one = await create_test_chapter(db_session, device_book, "One", chapter_number=1)
        long_overdue = await create_test_flashcard(db_session, device_book)
        just_forgotten = await create_test_flashcard(db_session, device_book)
        due_in_a_day = await create_test_flashcard(db_session, device_book)
        due_in_hours = await create_test_flashcard(db_session, device_book)
        suspended = await create_test_flashcard(db_session, device_book, status="suspended")
        await create_test_flashcard(db_session, test_book, question="Another book's card")
        await record_review(client, long_overdue.id, "good", T)
        await record_review(client, just_forgotten.id, "again", NOW - timedelta(days=1))
        await record_review(client, due_in_a_day.id, "good", NOW - timedelta(days=1))
        await record_review(client, due_in_hours.id, "again", NOW - timedelta(hours=1))
        chapterless = await create_test_flashcard(db_session, device_book)
        in_chapter_one = await create_test_flashcard(
            db_session, device_book, chapter_id=chapter_one.id
        )

        body = await fetched(plugin_client)

        ids = [flashcard["id"] for flashcard in body["flashcards"]]
        assert ids == [
            just_forgotten.id,
            long_overdue.id,
            due_in_hours.id,
            due_in_a_day.id,
            in_chapter_one.id,
            chapterless.id,
        ]
        assert suspended.id not in ids
        overdue = body["flashcards"][1]
        assert at(overdue["due"]) == await due_of(db_session, long_overdue)
        assert at(overdue["previews"]["again"]) == NOW + timedelta(hours=8)
        assert at(overdue["previews"]["good"]) > NOW + timedelta(days=2)

    @pytest.mark.parametrize("switch", [True, False])
    async def test_a_new_flashcard_comes_with_the_books_switch_and_its_previews(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        device_book: models.Book,
        switch: bool,
    ) -> None:
        device_book.review_at_session_start = switch
        chapter = await create_test_chapter(db_session, device_book, "On Attention")
        created = await create_test_flashcard(
            db_session, device_book, "What is attention?", "A filter.", chapter_id=chapter.id
        )

        body = await fetched(plugin_client)

        assert body["review_at_session_start"] is switch
        assert at(body["fetched_at"]) == NOW
        (flashcard,) = body["flashcards"]
        assert flashcard["id"] == created.id
        assert flashcard["question"] == "What is attention?"
        assert flashcard["answer"] == "A filter."
        assert flashcard["chapter_name"] == "On Attention"
        assert flashcard["due"] is None
        assert at(flashcard["previews"]["good"]) == NOW + timedelta(days=2)
        assert at(flashcard["previews"]["again"]) == NOW + timedelta(hours=8)

    async def test_an_unknown_book_is_not_found(self, plugin_client: AsyncClient) -> None:
        response = await fetch(plugin_client, "no-such-book")

        assert response.status_code == status.HTTP_404_NOT_FOUND

    async def test_another_users_book_is_not_found(
        self, plugin_client: AsyncClient, db_session: AsyncSession, other_user: models.User
    ) -> None:
        their_book = await create_test_book(
            db_session, other_user.id, "Their Book", ereader_book_id="their-book"
        )
        await create_test_flashcard(db_session, their_book)

        response = await fetch(plugin_client, "their-book")

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestPushFlashcardReviews:
    async def test_a_device_rating_reschedules_the_card(
        self, plugin_client: AsyncClient, db_session: AsyncSession, device_book: models.Book
    ) -> None:
        flashcard = await create_test_flashcard(db_session, device_book)

        outcome = await push(plugin_client, rating(flashcard, "easy", T))

        assert outcome == {"applied": 1, "ignored": 0}
        row = await stored(db_session, flashcard)
        assert row.last_review is not None
        assert as_aware(row.last_review) == T
        assert await due_of(db_session, flashcard) > T + timedelta(days=2)

    async def test_a_re_sent_push_changes_nothing(
        self, plugin_client: AsyncClient, db_session: AsyncSession, device_book: models.Book
    ) -> None:
        flashcard = await create_test_flashcard(db_session, device_book)
        await push(plugin_client, rating(flashcard, "good", T))
        first_due = await due_of(db_session, flashcard)

        resent = await push(plugin_client, rating(flashcard, "good", T))

        assert resent == {"applied": 1, "ignored": 0}
        assert await due_of(db_session, flashcard) == first_due
        assert await review_count(db_session, flashcard) == 1

    async def test_a_late_device_review_is_replayed_in_order(
        self,
        client: AsyncClient,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        device_book: models.Book,
    ) -> None:
        late = await create_test_flashcard(db_session, device_book)
        in_order = await create_test_flashcard(db_session, device_book)
        await record_review(client, late.id, "good", T + timedelta(days=5))
        await record_review(client, in_order.id, "again", T)
        await record_review(client, in_order.id, "good", T + timedelta(days=5))

        await push(plugin_client, rating(late, "again", T))

        assert await due_of(db_session, late) == await due_of(db_session, in_order)
        assert await review_count(db_session, late) == 2

    async def test_a_device_suspend_takes_the_card_out_of_the_fetch(
        self, plugin_client: AsyncClient, db_session: AsyncSession, device_book: models.Book
    ) -> None:
        flashcard = await create_test_flashcard(db_session, device_book)

        outcome = await push(plugin_client, suspend(flashcard))

        assert outcome == {"applied": 1, "ignored": 0}
        assert (await stored(db_session, flashcard)).status == "suspended"
        assert (await fetched(plugin_client))["flashcards"] == []

    async def test_entries_for_missing_foreign_or_suspended_flashcards_are_ignored(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        device_book: models.Book,
        other_user: models.User,
    ) -> None:
        their_book = await create_test_book(db_session, other_user.id, "Their Book")
        theirs = await create_test_flashcard(db_session, their_book)
        suspended = await create_test_flashcard(db_session, device_book, status="suspended")
        mine = await create_test_flashcard(db_session, device_book)
        deleted = await create_test_flashcard(db_session, device_book)
        await db_session.delete(deleted)
        await db_session.commit()

        outcome = await push(
            plugin_client,
            rating(deleted, "good", T),
            rating(theirs, "good", T),
            suspend(theirs),
            rating(suspended, "good", T),
            rating(mine, "good", T),
        )

        assert outcome == {"applied": 1, "ignored": 4}
        their_row = await stored(db_session, theirs)
        assert (their_row.status, their_row.due) == ("active", None)
        assert await review_count(db_session, suspended) == 0
        assert await review_count(db_session, mine) == 1

    @pytest.mark.parametrize(
        "fields",
        [
            {"rating": "good", "action": "suspend"},
            {"rating": "good", "action": "unsuspend"},
            {},
        ],
    )
    async def test_an_entry_with_both_or_neither_of_rating_and_action_is_refused(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        device_book: models.Book,
        fields: dict[str, str],
    ) -> None:
        flashcard = await create_test_flashcard(db_session, device_book)

        response = await plugin_client.post(
            "/api/v1/ereader/flashcard_reviews",
            json={
                "reviews": [{"flashcard_id": flashcard.id, "reviewed_at": T.isoformat(), **fields}]
            },
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        row = await stored(db_session, flashcard)
        assert (row.status, row.due) == ("active", None)
