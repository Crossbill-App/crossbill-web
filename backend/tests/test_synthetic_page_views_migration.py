"""Migration 097 gives every Reading Session without Page Views one covering its stored range."""

from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import CharacterOffset
from src.domain.reading.value_objects.session_offsets import SessionOffsets
from src.models import Book, PageView, ReadingSession
from tests.conftest import create_test_reading_session
from tests.migrations import load_migration

migration = load_migration("097_synthesize_page_views.py")

type Place = tuple[str, CharacterOffset]

STARTED = datetime(2025, 3, 4, 9, 30, tzinfo=UTC)
EARLIER: Place = ("/body/DocFragment[3]/body/p[2]/text().0", CharacterOffset(1200))
LATER: Place = ("/body/DocFragment[5]/body/p[7]/text().14", CharacterOffset(5400))
FURTHER: Place = ("/body/DocFragment[6]/body/p[1]/text().0", CharacterOffset(7100))


async def session_from(
    db_session: AsyncSession, book: Book, start: Place, end: Place, minutes: int = 25
) -> ReadingSession:
    return await create_test_reading_session(
        db_session,
        book,
        book.user_id,
        start_time=STARTED,
        minutes=minutes,
        start_xpoint=start[0],
        end_xpoint=end[0],
        offsets=SessionOffsets(start[1], end[1]),
    )


async def migrate(db_session: AsyncSession) -> None:
    await db_session.run_sync(
        lambda session: migration._synthesize_page_views(session.connection())
    )


async def page_views_of(db_session: AsyncSession, session: ReadingSession) -> list[PageView]:
    result = await db_session.execute(
        select(PageView).where(PageView.reading_session_id == session.id).order_by(PageView.id)
    )
    return list(result.scalars())


def ends_of(view: PageView) -> tuple[Place, Place]:
    return (view.start_xpoint, view.start_offset), (view.end_xpoint, view.end_offset)


async def test_a_session_without_page_views_gets_one_spanning_its_range_for_its_whole_duration(
    db_session: AsyncSession, test_book: Book
) -> None:
    session = await session_from(db_session, test_book, EARLIER, LATER, minutes=25)

    await migrate(db_session)

    [view] = await page_views_of(db_session, session)
    assert ends_of(view) == (EARLIER, LATER)
    assert view.shown_at == session.start_time
    assert view.duration_ms == 25 * 60 * 1000


async def test_a_session_that_stopped_earlier_in_the_book_than_it_began_gets_its_ends_in_book_order(
    db_session: AsyncSession, test_book: Book
) -> None:
    backward = await session_from(db_session, test_book, LATER, EARLIER, minutes=40)
    forward = await create_test_reading_session(
        db_session,
        test_book,
        test_book.user_id,
        start_time=STARTED,
        device_id="other",
        start_xpoint=LATER[0],
        end_xpoint=FURTHER[0],
        offsets=SessionOffsets(LATER[1], FURTHER[1]),
    )

    await migrate(db_session)

    [backward_view] = await page_views_of(db_session, backward)
    [forward_view] = await page_views_of(db_session, forward)
    assert (ends_of(backward_view), backward_view.duration_ms) == ((EARLIER, LATER), 40 * 60_000)
    assert (ends_of(forward_view), forward_view.duration_ms) == ((LATER, FURTHER), 20 * 60_000)


async def test_a_session_that_already_has_page_views_is_left_as_it_is(
    db_session: AsyncSession, test_book: Book
) -> None:
    session = await session_from(db_session, test_book, EARLIER, LATER)
    recorded = PageView(
        reading_session_id=session.id,
        start_xpoint=LATER[0],
        end_xpoint=LATER[0],
        start_offset=LATER[1],
        end_offset=LATER[1],
        shown_at=STARTED,
        duration_ms=4000,
    )
    db_session.add(recorded)
    await db_session.commit()

    await migrate(db_session)

    assert [view.id for view in await page_views_of(db_session, session)] == [recorded.id]


async def test_a_session_without_page_views_or_a_stored_range_stops_the_migration(
    db_session: AsyncSession, test_book: Book
) -> None:
    placed = await session_from(db_session, test_book, EARLIER, LATER)
    unplaced = await create_test_reading_session(
        db_session, test_book, test_book.user_id, start_time=STARTED, device_id="other"
    )

    with pytest.raises(RuntimeError, match=rf"ids {unplaced.id}\."):
        await migrate(db_session)
    assert await page_views_of(db_session, placed) == []


async def test_a_session_without_page_views_lasting_longer_than_a_day_stops_the_migration(
    db_session: AsyncSession, test_book: Book
) -> None:
    left_open = await session_from(db_session, test_book, EARLIER, LATER, minutes=24 * 60 + 1)

    with pytest.raises(RuntimeError, match=rf"ids {left_open.id}\."):
        await migrate(db_session)
    assert await page_views_of(db_session, left_open) == []
