"""Writing one session repeatedly, which is how a session read in the browser is recorded.

The store's own contract -- what a write leaves in the row, and that none commits --
which no endpoint shows on its own.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator
from src.domain.common.time import as_aware
from src.domain.common.value_objects import (
    BookId,
    ReadingSessionId,
    UserId,
)
from src.domain.reading.entities.reading_session import ReadingSession, StoredPageViews
from src.infrastructure.reading.orm.reading_session_model import (
    ReadingSession as ReadingSessionORM,
)
from src.infrastructure.reading.repositories.reading_session_store import ReadingSessionStore
from src.models import Book, User
from tests.reading_session_helpers import locator_at, place, shown

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
READER = UserId(1)
OTHER_READER = UserId(2)


@pytest.fixture
def store(db_session: AsyncSession) -> ReadingSessionStore:
    return ReadingSessionStore(db_session)


async def inserted(store: ReadingSessionStore, session: ReadingSession) -> ReadingSession:
    session.id = await store.insert(session, locator_at(3))
    return session


def a_session(book: Book, reader: UserId = READER) -> ReadingSession:
    return ReadingSession.create(
        user_id=reader,
        book_id=BookId(book.id),
        start_time=STARTED,
        end_time=STARTED,
        stopped_at=place(3),
        device_id="crossbill-web-reader",
    )


async def stored_locator(db_session: AsyncSession, session_id: ReadingSessionId) -> Locator:
    stored = await db_session.scalar(
        select(ReadingSessionORM.end_locator).where(ReadingSessionORM.id == session_id.value)
    )
    assert stored is not None
    return Locator.from_dict(stored)


async def row_count(db_session: AsyncSession) -> int:
    return (await db_session.execute(select(func.count(ReadingSessionORM.id)))).scalar_one()


async def content_hash(db_session: AsyncSession, session_id: ReadingSessionId) -> str:
    return (
        await db_session.execute(
            select(ReadingSessionORM.content_hash).where(ReadingSessionORM.id == session_id.value)
        )
    ).scalar_one()


class TestInsertingASession:
    async def test_a_new_session_is_inserted_with_its_locator(
        self, store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
    ) -> None:
        session_id = await store.insert(a_session(test_book), locator_at(3))

        assert session_id.value > 0
        assert await row_count(db_session) == 1
        assert await stored_locator(db_session, session_id) == locator_at(3)

    async def test_no_write_is_committed(
        self, store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
    ) -> None:
        """The use case commits, so a write it abandons leaves nothing behind."""
        await store.insert(a_session(test_book), locator_at(3))

        await db_session.rollback()

        assert await row_count(db_session) == 0


class TestUpdatingASession:
    async def test_updating_an_extended_session_rewrites_its_own_row(
        self, store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
    ) -> None:
        """The web reader writes one session as the reading goes on, not one per write."""
        opened = await inserted(store, a_session(test_book))

        opened.extend_to(STARTED + timedelta(minutes=20), place=place(12))
        assert await store.update(opened, locator_at(12))

        assert await row_count(db_session) == 1
        # Reads the row rather than the instance `update` just mutated, which the
        # session would otherwise hand back from its identity map.
        await db_session.flush()
        db_session.expunge_all()
        stored = await store.load(opened.id, READER)
        assert stored is not None
        assert as_aware(stored.end_time) == STARTED + timedelta(minutes=20)
        assert stored.stopped_at == place(12)
        assert await stored_locator(db_session, opened.id) == locator_at(12)

    async def test_updating_a_session_without_a_locator_keeps_the_stored_one(
        self, store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
    ) -> None:
        opened = await inserted(store, a_session(test_book))

        opened.extend_to(STARTED + timedelta(minutes=20))
        await store.update(opened, None)

        assert await stored_locator(db_session, opened.id) == locator_at(3)

    async def test_extending_a_session_leaves_the_identity_it_deduplicates_on(
        self, store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
    ) -> None:
        """Nothing `content_hash` is built from changes as a session is extended.

        Reloaded first, the way a later write finds the session it is continuing: that is
        the path where the store has dropped the zone the hash was first built from.
        """
        opened = await inserted(store, a_session(test_book))
        await db_session.commit()
        original = await content_hash(db_session, opened.id)

        db_session.expunge_all()
        reloaded = await store.load(opened.id, READER)
        assert reloaded is not None
        reloaded.extend_to(STARTED + timedelta(minutes=20))
        await store.update(reloaded, None)
        await db_session.commit()

        assert await content_hash(db_session, opened.id) == original

    async def test_updating_a_session_that_is_gone_writes_nothing(
        self, store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
    ) -> None:
        """Not silently re-inserted under the id it claims: the row it names was deleted."""
        vanished = a_session(test_book)
        vanished.id = ReadingSessionId(4242)
        vanished.record_page_views([shown(3, 60, STARTED)])

        assert not await store.update(vanished, None)

        assert await row_count(db_session) == 0


class TestLoadingASession:
    async def test_the_readers_own_session_is_returned(
        self, store: ReadingSessionStore, test_book: Book
    ) -> None:
        saved = await inserted(store, a_session(test_book))

        found = await store.load(saved.id, READER)

        assert found is not None
        assert found.id == saved.id
        assert found.stopped_at == place(3)

    async def test_it_carries_what_is_stored_of_its_page_views(
        self, store: ReadingSessionStore, test_book: Book
    ) -> None:
        session = a_session(test_book)
        session.record_page_views([shown(3, 60, STARTED), shown(4, 45, STARTED)])
        saved = await inserted(store, session)

        found = await store.load(saved.id, READER)

        assert found is not None
        assert found.stored_page_views == StoredPageViews(
            count=2, reading_time=timedelta(seconds=105)
        )

    async def test_another_readers_session_reads_as_absent(
        self, store: ReadingSessionStore, test_book: Book, db_session: AsyncSession
    ) -> None:
        db_session.add(User(id=OTHER_READER.value, email="other@test.com"))
        await db_session.commit()
        theirs = await inserted(store, a_session(test_book, reader=OTHER_READER))

        assert await store.load(theirs.id, READER) is None

    async def test_an_id_nobody_has_reads_as_absent(self, store: ReadingSessionStore) -> None:
        assert await store.load(ReadingSessionId(4242), READER) is None
