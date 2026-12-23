"""Rewriting a stored session, in the cases no endpoint can bring about on purpose."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.value_objects import BookId, ReadingSessionId, UserId
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.exceptions import ReadingSessionNotFoundError
from src.infrastructure.reading.orm.reading_session_model import (
    ReadingSession as ReadingSessionORM,
)
from src.infrastructure.reading.repositories.reading_session_store import ReadingSessionStore
from src.models import Book
from tests.page_view_builders import build_page_view

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
READER = UserId(1)


def begun(book: Book) -> ReadingSession:
    return ReadingSession.begin(
        user_id=READER,
        book_id=BookId(book.id),
        device_id=WEB_READER_DEVICE_ID,
        page_views=[build_page_view(3, STARTED)],
    )


@pytest.fixture
def store(db_session: AsyncSession) -> ReadingSessionStore:
    return ReadingSessionStore(db_session)


async def stored_row(db_session: AsyncSession, session_id: ReadingSessionId) -> ReadingSessionORM:
    row = await db_session.scalar(
        select(ReadingSessionORM)
        .where(ReadingSessionORM.id == session_id.value)
        .execution_options(populate_existing=True)
    )
    assert row is not None
    return row


async def test_extending_a_reloaded_reading_session_leaves_the_identity_it_deduplicates_on(
    store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
) -> None:
    """Reloaded first, as the next write finds it: on SQLite the start comes back naive."""
    session_id = await store.insert(begun(test_book))
    original = await stored_row(db_session, session_id)
    identity = (original.start_time, original.content_hash)
    db_session.expunge_all()

    latest = await store.find_latest(BookId(test_book.id), READER, WEB_READER_DEVICE_ID)
    assert latest is not None
    latest.extend([build_page_view(4, STARTED + timedelta(minutes=20))])
    await store.update(latest)

    extended = await stored_row(db_session, session_id)
    assert (extended.start_time, extended.content_hash) == identity


async def test_extending_a_reading_session_that_is_gone_is_refused(
    store: ReadingSessionStore, test_book: Book
) -> None:
    """Not silently re-inserted under the id it claims: the row it names was deleted."""
    vanished = begun(test_book)
    vanished.id = ReadingSessionId(4242)
    vanished.extend([build_page_view(4, STARTED + timedelta(minutes=1))])

    with pytest.raises(ReadingSessionNotFoundError):
        await store.update(vanished)
