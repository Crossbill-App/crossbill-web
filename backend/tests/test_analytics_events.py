"""Recording Analytics Events from the web app."""

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.analytics.services.analytics_event_recorder import AnalyticsEventRecorder
from src.domain.analytics.entities.analytics_event import AnalyticsEvent as DomainAnalyticsEvent
from src.domain.analytics.entities.analytics_event import FormFactor, Viewport
from src.domain.analytics.exceptions import AnalyticsDisabledError
from src.domain.common.value_objects import BookId, ChapterId, UserId
from src.domain.reading.exceptions import ChapterNotFoundError
from src.infrastructure.analytics.repositories.analytics_consent_repository import (
    AnalyticsConsentRepository,
)
from src.infrastructure.analytics.repositories.analytics_event_repository import (
    AnalyticsEventRepository,
)
from src.infrastructure.library.repositories.book_repository import BookRepository
from src.infrastructure.library.repositories.chapter_repository import ChapterRepository
from src.models import AnalyticsConsent, AnalyticsEvent, Book, Chapter, User
from tests.conftest import create_test_book, create_test_chapter

EVENTS_URL = "/api/v1/analytics/events"
CONSENT_URL = "/api/v1/analytics/consent"
USER_AGENT = "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X)"


async def grant_consent(db_session: AsyncSession, user: User) -> None:
    db_session.add(AnalyticsConsent(user_id=user.id, granted_at=datetime.now(UTC)))
    await db_session.commit()


@pytest.fixture
async def consent(db_session: AsyncSession, test_user: User) -> None:
    await grant_consent(db_session, test_user)


def page_viewed(route: str, book_id: int | None = None) -> dict[str, Any]:
    return {
        "event": {"name": "page_viewed", "route": route, "book_id": book_id},
        "form_factor": "phone",
        "viewport": {"width": 390, "height": 844},
    }


async def stored_events(db_session: AsyncSession) -> list[AnalyticsEvent]:
    rows = select(AnalyticsEvent).order_by(AnalyticsEvent.id)
    return list((await db_session.scalars(rows.execution_options(populate_existing=True))).all())


def stored_event_row(
    user: User, book: Book | None = None, chapter: Chapter | None = None
) -> AnalyticsEvent:
    return AnalyticsEvent(
        user_id=user.id,
        name="page_viewed",
        received_at=datetime.now(UTC),
        form_factor="desktop",
        viewport_width=1440,
        viewport_height=900,
        user_agent=USER_AGENT,
        book_id=book.id if book else None,
        chapter_id=chapter.id if chapter else None,
        payload={"route": "/book/$bookId"},
    )


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_a_page_viewed_event_is_stored_with_its_route_template_book_and_request_context(
    client: AsyncClient, db_session: AsyncSession, test_user: User, test_book: Book
) -> None:
    before = datetime.now(UTC)
    response = await client.post(
        EVENTS_URL,
        json=page_viewed("/book/$bookId/flashcards", test_book.id),
        headers={"User-Agent": USER_AGENT},
    )
    after = datetime.now(UTC)

    assert response.status_code == 204
    [event] = await stored_events(db_session)
    assert event.user_id == test_user.id
    assert event.name == "page_viewed"
    assert before <= event.received_at.replace(tzinfo=UTC) <= after
    assert event.form_factor == "phone"
    assert (event.viewport_width, event.viewport_height) == (390, 844)
    assert event.user_agent == USER_AGENT
    assert event.book_id == test_book.id
    assert event.chapter_id is None
    assert event.payload == {"route": "/book/$bookId/flashcards"}


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_a_page_viewed_event_of_a_route_without_a_book_stores_no_book(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await client.post(
        EVENTS_URL, json=page_viewed("/settings") | {"form_factor": "desktop"}
    )

    assert response.status_code == 204
    [event] = await stored_events(db_session)
    assert event.book_id is None
    assert event.form_factor == "desktop"
    assert event.payload == {"route": "/settings"}


@pytest.mark.usefixtures("consent")
async def test_recording_while_analytics_is_off_answers_403_and_stores_nothing(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await client.post(EVENTS_URL, json=page_viewed("/settings"))

    assert response.status_code == 403
    assert await stored_events(db_session) == []


@pytest.mark.usefixtures("analytics_enabled")
async def test_recording_without_consent_answers_403_and_stores_nothing(
    client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    await grant_consent(db_session, other_user)

    response = await client.post(EVENTS_URL, json=page_viewed("/settings"))

    assert response.status_code == 403
    assert await stored_events(db_session) == []


@pytest.mark.usefixtures("analytics_enabled", "consent")
@pytest.mark.parametrize(
    "body",
    [
        page_viewed("/settings") | {"event": {"name": "page_left", "route": "/settings"}},
        page_viewed("/settings") | {"event": {"route": "/settings"}},
        page_viewed("/settings") | {"event": {"name": "page_viewed"}},
        page_viewed("/settings") | {"event": {"name": "page_viewed", "route": "settings"}},
        page_viewed("/settings")
        | {"event": {"name": "page_viewed", "route": "/settings", "path": "/settings"}},
        page_viewed("/settings") | {"form_factor": "watch"},
        page_viewed("/settings") | {"viewport": {"width": 0, "height": 844}},
        {"event": {"name": "page_viewed", "route": "/settings"}, "form_factor": "phone"},
    ],
    ids=[
        "unknown event",
        "no name",
        "no route",
        "relative route",
        "unknown field",
        "unknown form factor",
        "empty viewport",
        "no viewport",
    ],
)
async def test_a_malformed_event_answers_422_and_stores_nothing(
    client: AsyncClient, db_session: AsyncSession, body: dict[str, Any]
) -> None:
    response = await client.post(EVENTS_URL, json=body)

    assert response.status_code == 422
    assert await stored_events(db_session) == []


def feature_event(event: dict[str, Any]) -> dict[str, Any]:
    return {"event": event, "form_factor": "tablet", "viewport": {"width": 800, "height": 1200}}


@pytest.mark.usefixtures("analytics_enabled", "consent")
@pytest.mark.parametrize(
    ("name", "names_the_chapter", "payload"),
    [
        ("chapter_digest_opened", True, {}),
        ("chapter_digest_question_answered", True, {}),
        ("ai_chat_session_opened", True, {"kind": "quiz"}),
        ("ai_chat_session_opened", True, {"kind": "discussion"}),
        ("note_editor_opened", False, {"note": "new"}),
        ("note_editor_opened", False, {"note": "existing"}),
        ("gist_editor_opened", True, {}),
        ("review_opened", False, {"opened_from": "flashcards_page"}),
        ("review_finished", False, {"opened_from": "flashcards_page"}),
    ],
)
async def test_a_feature_event_is_stored_with_its_book_chapter_and_payload(
    client: AsyncClient,
    db_session: AsyncSession,
    test_book: Book,
    test_chapter: Chapter,
    name: str,
    names_the_chapter: bool,
    payload: dict[str, Any],
) -> None:
    chapter = {"chapter_id": test_chapter.id} if names_the_chapter else {}
    event = {"name": name, "book_id": test_book.id} | chapter | payload

    response = await client.post(EVENTS_URL, json=feature_event(event))

    assert response.status_code == 204
    [stored] = await stored_events(db_session)
    assert stored.name == name
    assert stored.book_id == test_book.id
    assert stored.chapter_id == (test_chapter.id if names_the_chapter else None)
    assert stored.payload == payload


@pytest.mark.usefixtures("analytics_enabled", "consent")
@pytest.mark.parametrize("name", ["review_opened", "review_finished"])
async def test_a_review_from_the_landing_page_stores_no_book(
    client: AsyncClient, db_session: AsyncSession, name: str
) -> None:
    event = {"name": name, "book_id": None, "opened_from": "landing_page"}

    response = await client.post(EVENTS_URL, json=feature_event(event))

    assert response.status_code == 204
    [stored] = await stored_events(db_session)
    assert (stored.name, stored.book_id) == (name, None)
    assert stored.payload == {"opened_from": "landing_page"}


@pytest.mark.usefixtures("analytics_enabled", "consent")
@pytest.mark.parametrize(
    "event",
    [
        {"name": "chapter_digest_opened", "book_id": 1},
        {"name": "chapter_digest_opened", "chapter_id": 1},
        {"name": "chapter_digest_opened", "book_id": 1, "chapter_id": 0},
        {
            "name": "chapter_digest_question_answered",
            "book_id": 1,
            "chapter_id": 1,
            "answer": "It gates what is kept.",
        },
        {"name": "chapter_digest_question_answered", "book_id": 1},
        {"name": "ai_chat_session_opened", "book_id": 1, "chapter_id": 1},
        {"name": "ai_chat_session_opened", "book_id": 1, "chapter_id": 1, "kind": "chat"},
        {"name": "note_editor_opened", "book_id": 1},
        {"name": "note_editor_opened", "book_id": 1, "note": "draft"},
        {"name": "note_editor_opened", "book_id": 1, "note": "new", "body": "My thoughts"},
        {"name": "gist_editor_opened", "book_id": 1},
        {"name": "gist_editor_opened", "book_id": 1, "chapter_id": 1, "body": "A first pass."},
        {"name": "review_opened", "book_id": 1},
        {"name": "review_opened", "book_id": 1, "opened_from": "e_reader"},
        {"name": "review_opened", "opened_from": "flashcards_page"},
        {"name": "review_opened", "book_id": None, "opened_from": "flashcards_page"},
        {"name": "review_finished", "book_id": 1, "opened_from": "landing_page"},
        {"name": "review_finished", "opened_from": "landing_page"},
        {
            "name": "review_finished",
            "book_id": 1,
            "opened_from": "flashcards_page",
            "chapter_id": 1,
        },
    ],
    ids=[
        "digest opened without a chapter",
        "digest opened without a book",
        "digest opened of no chapter",
        "answered with the answer text",
        "answered without a chapter",
        "ai chat session without a kind",
        "ai chat session of an unknown kind",
        "note editor without new or existing",
        "note editor neither new nor existing",
        "note editor with the note body",
        "gist editor without a chapter",
        "gist editor with the gist",
        "review opened from nowhere",
        "review opened from an unknown place",
        "review from the flashcards page without its book",
        "review from the flashcards page of no book",
        "review from the landing page with a book",
        "review from the landing page without a null book",
        "review finished with a chapter",
    ],
)
async def test_a_malformed_feature_event_answers_422_and_stores_nothing(
    client: AsyncClient, db_session: AsyncSession, event: dict[str, Any]
) -> None:
    response = await client.post(EVENTS_URL, json=feature_event(event))

    assert response.status_code == 422
    assert await stored_events(db_session) == []


@pytest.mark.usefixtures("analytics_enabled", "consent")
@pytest.mark.parametrize("of_another_user", [True, False], ids=["another user's", "the user's"])
async def test_a_feature_event_naming_a_chapter_of_another_book_answers_404_and_stores_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_book: Book,
    other_user: User,
    of_another_user: bool,
) -> None:
    owner = other_user if of_another_user else test_user
    elsewhere = await create_test_book(db_session, owner.id, "Another")
    chapter = await create_test_chapter(db_session, elsewhere, "Chapter 1")
    event = {"name": "chapter_digest_opened", "book_id": test_book.id, "chapter_id": chapter.id}

    response = await client.post(EVENTS_URL, json=feature_event(event))

    assert response.status_code == 404
    assert await stored_events(db_session) == []


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_a_page_viewed_event_of_another_users_book_answers_404_and_stores_nothing(
    client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    others_book = await create_test_book(db_session, other_user.id, "Not yours")

    response = await client.post(EVENTS_URL, json=page_viewed("/book/$bookId", others_book.id))

    assert response.status_code == 404
    assert await stored_events(db_session) == []


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_withdrawing_consent_deletes_the_users_events_only(
    client: AsyncClient, db_session: AsyncSession, other_user: User
) -> None:
    await grant_consent(db_session, other_user)
    db_session.add(stored_event_row(other_user))
    await db_session.commit()
    await client.post(EVENTS_URL, json=page_viewed("/settings"))

    response = await client.delete(CONSENT_URL)

    assert response.status_code == 204
    assert [event.user_id for event in await stored_events(db_session)] == [other_user.id]


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_deleting_a_book_keeps_its_events_with_book_and_chapter_cleared(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: User,
    test_book: Book,
    test_chapter: Chapter,
) -> None:
    db_session.add(stored_event_row(test_user, test_book, test_chapter))
    await db_session.commit()

    response = await client.delete(f"/api/v1/books/{test_book.id}")

    assert response.status_code == 204
    [event] = await stored_events(db_session)
    assert (event.book_id, event.chapter_id) == (None, None)
    assert event.payload == {"route": "/book/$bookId"}


async def test_deleting_a_user_deletes_their_events(
    db_session: AsyncSession, test_user: User, other_user: User
) -> None:
    for user in (test_user, other_user):
        await grant_consent(db_session, user)
        db_session.add(stored_event_row(user))
    await db_session.commit()

    await db_session.execute(delete(User).where(User.id == other_user.id))
    await db_session.commit()

    assert [event.user_id for event in await stored_events(db_session)] == [test_user.id]


def recorder(db_session: AsyncSession) -> AnalyticsEventRecorder:
    return AnalyticsEventRecorder(
        analytics_consent_repository=AnalyticsConsentRepository(db_session),
        analytics_event_repository=AnalyticsEventRepository(db_session),
        book_repository=BookRepository(db_session),
        chapter_repository=ChapterRepository(db_session),
    )


def chapter_event(user: User, book: Book, chapter: Chapter) -> DomainAnalyticsEvent:
    return DomainAnalyticsEvent(
        user_id=UserId(user.id),
        name="chapter_digest_opened",
        received_at=datetime.now(UTC),
        form_factor=FormFactor.TABLET,
        viewport=Viewport(width=800, height=1200),
        user_agent=None,
        book_id=BookId(book.id),
        chapter_id=ChapterId(chapter.id),
        payload={},
    )


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_an_event_naming_a_chapter_of_its_book_is_stored_with_both(
    db_session: AsyncSession, test_user: User, test_book: Book, test_chapter: Chapter
) -> None:
    await recorder(db_session).record(chapter_event(test_user, test_book, test_chapter))

    [event] = await stored_events(db_session)
    assert (event.book_id, event.chapter_id) == (test_book.id, test_chapter.id)
    assert event.form_factor == "tablet"


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_an_event_naming_a_chapter_of_another_book_is_not_found(
    db_session: AsyncSession, test_user: User, test_book: Book
) -> None:
    other_book = await create_test_book(db_session, test_user.id, "Another")
    chapter = await create_test_chapter(db_session, other_book, "Chapter 1")

    with pytest.raises(ChapterNotFoundError):
        await recorder(db_session).record(chapter_event(test_user, test_book, chapter))

    assert await stored_events(db_session) == []


@pytest.mark.usefixtures("analytics_enabled", "consent")
async def test_an_event_naming_another_users_chapter_is_not_found(
    db_session: AsyncSession, test_user: User, test_book: Book, other_user: User
) -> None:
    others_book = await create_test_book(db_session, other_user.id, "Not yours")
    chapter = await create_test_chapter(db_session, others_book, "Chapter 1")

    with pytest.raises(ChapterNotFoundError):
        await recorder(db_session).record(chapter_event(test_user, test_book, chapter))

    assert await stored_events(db_session) == []


@pytest.mark.usefixtures("consent")
async def test_the_recorder_stores_nothing_while_analytics_is_off(
    db_session: AsyncSession, test_user: User, test_book: Book, test_chapter: Chapter
) -> None:
    with pytest.raises(AnalyticsDisabledError):
        await recorder(db_session).record(chapter_event(test_user, test_book, test_chapter))

    assert await stored_events(db_session) == []
