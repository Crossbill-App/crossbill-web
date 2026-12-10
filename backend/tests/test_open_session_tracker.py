"""Which Reading Session a write from the browser is given to.

Driven at the tracker with the real recorder and store behind it: the endpoint shows
these choices only together with the position it stores.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.web_reader.services.open_session_tracker import (
    OpenSessionTracker,
    OpenSessionWrite,
)
from src.domain.common.time import as_aware
from src.domain.common.value_objects import (
    BookId,
    ReadingSessionId,
    UserId,
)
from src.domain.reading.value_objects.page_view import PageView
from src.models import Book
from tests.reading_session_helpers import (
    a_recorder,
    place,
    shown,
    stop_at,
    stored_reading_seconds,
    stored_sessions,
)

OPENED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
IDLE_GAP = timedelta(minutes=30)
MINIMUM = timedelta(minutes=2)
READER = UserId(1)


@pytest.fixture
def tracker(db_session: AsyncSession) -> OpenSessionTracker:
    recorder = a_recorder(db_session, MINIMUM)
    return OpenSessionTracker(recorder, IDLE_GAP)


def a_write(
    book: Book,
    after: timedelta,
    open_session: ReadingSessionId | None,
    reached: int | None = None,
    page_views: list[PageView] | None = None,
    overtaken: bool = False,
    closing: bool = False,
) -> OpenSessionWrite:
    return OpenSessionWrite(
        book_id=BookId(book.id),
        user_id=READER,
        now=OPENED + after,
        open_session=open_session,
        overtaken=overtaken,
        reached=stop_at(reached) if reached else None,
        page_views=page_views or [],
        closing=closing,
    )


async def opened(tracker: OpenSessionTracker, book: Book) -> ReadingSessionId:
    """The session a write opening the book at paragraph 3 begins."""
    session_id = await tracker.take(a_write(book, timedelta(), None, reached=3))
    assert session_id is not None
    return session_id


async def test_a_write_within_the_idle_gap_extends_the_open_session(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    first = await opened(tracker, test_book)

    now_open = await tracker.take(
        a_write(test_book, IDLE_GAP, first, reached=8, page_views=[shown(3, 40, OPENED)])
    )

    assert now_open == first
    (stored,) = await stored_sessions(db_session)
    assert as_aware(stored.end_time) == OPENED + IDLE_GAP
    assert stored.end_offset == place(8).offset
    assert await stored_reading_seconds(db_session, first.value) == [40]


async def test_a_write_after_the_idle_gap_begins_a_session_and_leaves_its_page_views_to_the_old(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    first = await opened(tracker, test_book)
    late = IDLE_GAP + timedelta(seconds=1)

    now_open = await tracker.take(
        a_write(test_book, late, first, reached=8, page_views=[shown(3, 40, OPENED)])
    )

    assert now_open is not None
    assert now_open != first
    old, new = await stored_sessions(db_session)
    assert as_aware(old.end_time) == OPENED
    assert as_aware(new.start_time) == OPENED + late
    assert await stored_reading_seconds(db_session, first.value) == [40]
    assert await stored_reading_seconds(db_session, now_open.value) == []


async def test_a_write_that_moved_nothing_after_the_idle_gap_opens_no_session(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    first = await opened(tracker, test_book)

    now_open = await tracker.take(a_write(test_book, IDLE_GAP * 2, first))

    assert now_open is None
    assert len(await stored_sessions(db_session)) == 1


async def test_an_overtaken_write_gives_its_page_views_to_the_open_session_unextended(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    first = await opened(tracker, test_book)

    now_open = await tracker.take(
        a_write(
            test_book,
            timedelta(minutes=5),
            first,
            page_views=[shown(3, 40, OPENED)],
            overtaken=True,
            closing=True,
        )
    )

    assert now_open is None
    (stored,) = await stored_sessions(db_session)
    assert as_aware(stored.end_time) == OPENED
    assert await stored_reading_seconds(db_session, first.value) == [40]


async def test_an_overtaken_write_with_no_session_open_stores_nothing(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    now_open = await tracker.take(
        a_write(test_book, timedelta(), None, page_views=[shown(3, 40, OPENED)], overtaken=True)
    )

    assert now_open is None
    assert await stored_sessions(db_session) == []


async def test_a_closing_write_keeps_a_session_read_for_the_minimum_and_leaves_none_open(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    first = await opened(tracker, test_book)

    now_open = await tracker.take(
        a_write(
            test_book,
            timedelta(minutes=5),
            first,
            reached=8,
            page_views=[shown(3, 120, OPENED)],
            closing=True,
        )
    )

    assert now_open is None
    (stored,) = await stored_sessions(db_session)
    assert as_aware(stored.end_time) == OPENED + timedelta(minutes=5)


async def test_a_closing_write_deletes_a_session_read_for_less(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    first = await opened(tracker, test_book)

    await tracker.take(
        a_write(
            test_book,
            timedelta(minutes=5),
            first,
            page_views=[shown(3, 119, OPENED)],
            closing=True,
        )
    )

    assert await stored_sessions(db_session) == []


async def test_a_session_deleted_by_another_tab_is_not_continued(
    tracker: OpenSessionTracker, test_book: Book, db_session: AsyncSession
) -> None:
    """The pointer still names it, so the next write that moved begins a new one."""
    first = await opened(tracker, test_book)
    await tracker.take(a_write(test_book, timedelta(minutes=1), first, closing=True))

    now_open = await tracker.take(a_write(test_book, timedelta(minutes=2), first, reached=8))

    # SQLite hands a deleted row's id out again, so the session is told by its start.
    assert now_open is not None
    (stored,) = await stored_sessions(db_session)
    assert as_aware(stored.start_time) == OPENED + timedelta(minutes=2)
