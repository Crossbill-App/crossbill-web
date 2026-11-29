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

CLIENT_BOOK_ID = "device-book"
T = datetime(2026, 11, 1, 9, 0, tzinfo=UTC)
NOW = T + timedelta(days=10)


@pytest.fixture
async def device_book(db_session: AsyncSession, test_user: models.User) -> models.Book:
    return await create_test_book(
        db_session, test_user.id, "Device Book", client_book_id=CLIENT_BOOK_ID
    )


async def fetch(plugin_client: AsyncClient, client_book_id: str = CLIENT_BOOK_ID) -> Response:
    with readers_now(NOW):
        return await plugin_client.get(f"/api/v1/ereader/books/{client_book_id}/flashcards")


async def fetched(plugin_client: AsyncClient) -> dict[str, Any]:
    response = await fetch(plugin_client)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def upload(plugin_client: AsyncClient, *entries: dict[str, object]) -> dict[str, int]:
    response = await plugin_client.post(
        "/api/v1/ereader/flashcard_reviews", json={"reviews": list(entries)}
    )
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


def rating(card: models.Flashcard, value: str, at: datetime) -> dict[str, object]:
    return {"flashcard_id": card.id, "rating": value, "reviewed_at": at.isoformat()}


def suspend(card: models.Flashcard) -> dict[str, object]:
    return {"flashcard_id": card.id, "action": "suspend"}


async def stored(db_session: AsyncSession, card: models.Flashcard) -> models.Flashcard:
    row = await db_session.get(models.Flashcard, card.id, populate_existing=True)
    assert row is not None
    return row


async def review_count(db_session: AsyncSession, card: models.Flashcard) -> int:
    count = await db_session.scalar(
        select(func.count(models.FlashcardReview.id)).where(
            models.FlashcardReview.flashcard_id == card.id
        )
    )
    return count or 0


async def due_of(db_session: AsyncSession, card: models.Flashcard) -> datetime:
    due = (await stored(db_session, card)).due
    assert due is not None
    return as_aware(due)


class TestFetchFlashcards:
    async def test_due_cards_come_first_then_cards_not_yet_due_soonest_first_then_new_ones(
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

        ids = [card["id"] for card in body["flashcards"]]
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
    async def test_a_new_card_comes_with_the_books_switch_and_its_previews(
        self,
        plugin_client: AsyncClient,
        db_session: AsyncSession,
        device_book: models.Book,
        switch: bool,
    ) -> None:
        device_book.review_at_session_start = switch
        chapter = await create_test_chapter(db_session, device_book, "On Attention")
        card = await create_test_flashcard(
            db_session, device_book, "What is attention?", "A filter.", chapter_id=chapter.id
        )

        body = await fetched(plugin_client)

        assert body["review_at_session_start"] is switch
        assert at(body["fetched_at"]) == NOW
        (flashcard,) = body["flashcards"]
        assert flashcard["id"] == card.id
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
            db_session, other_user.id, "Their Book", client_book_id="their-book"
        )
        await create_test_flashcard(db_session, their_book)

        response = await fetch(plugin_client, "their-book")

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestUploadReviews:
    async def test_a_device_rating_reschedules_the_card(
        self, plugin_client: AsyncClient, db_session: AsyncSession, device_book: models.Book
    ) -> None:
        card = await create_test_flashcard(db_session, device_book)

        outcome = await upload(plugin_client, rating(card, "easy", T))

        assert outcome == {"applied": 1, "ignored": 0}
        row = await stored(db_session, card)
        assert row.last_review is not None
        assert as_aware(row.last_review) == T
        assert await due_of(db_session, card) > T + timedelta(days=2)

    async def test_a_re_sent_upload_changes_nothing(
        self, plugin_client: AsyncClient, db_session: AsyncSession, device_book: models.Book
    ) -> None:
        card = await create_test_flashcard(db_session, device_book)
        await upload(plugin_client, rating(card, "good", T))
        first_due = await due_of(db_session, card)

        resent = await upload(plugin_client, rating(card, "good", T))

        assert resent == {"applied": 1, "ignored": 0}
        assert await due_of(db_session, card) == first_due
        assert await review_count(db_session, card) == 1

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

        await upload(plugin_client, rating(late, "again", T))

        assert await due_of(db_session, late) == await due_of(db_session, in_order)
        assert await review_count(db_session, late) == 2

    async def test_a_device_suspend_takes_the_card_out_of_the_fetch(
        self, plugin_client: AsyncClient, db_session: AsyncSession, device_book: models.Book
    ) -> None:
        card = await create_test_flashcard(db_session, device_book)

        outcome = await upload(plugin_client, suspend(card))

        assert outcome == {"applied": 1, "ignored": 0}
        assert (await stored(db_session, card)).status == "suspended"
        assert (await fetched(plugin_client))["flashcards"] == []

    async def test_entries_for_missing_foreign_or_suspended_cards_are_ignored(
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

        outcome = await upload(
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
        card = await create_test_flashcard(db_session, device_book)

        response = await plugin_client.post(
            "/api/v1/ereader/flashcard_reviews",
            json={"reviews": [{"flashcard_id": card.id, "reviewed_at": T.isoformat(), **fields}]},
        )

        assert response.status_code == status.HTTP_422_UNPROCESSABLE_CONTENT
        row = await stored(db_session, card)
        assert (row.status, row.due) == ("active", None)
