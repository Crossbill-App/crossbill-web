"""The Web Reader's Page Views, assigned and stored through the real recorder and store."""

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.services.reading_session_recorder import ReadingSessionRecorder
from src.application.web_reader.services.reading_session_assigner import ReadingSessionAssigner
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, Placement, UserId, XPoint, XPointRange
from src.domain.reading.value_objects.page_view import PageView
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocationsService,
)
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.repositories.reading_session_store import ReadingSessionStore
from src.infrastructure.web_reader.repositories.book_row_lock import BookRowLock
from src.models import Book
from tests.conftest import MINIMAL_EPUB

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
IDLE_GAP = timedelta(minutes=30)


def paragraph(number: int) -> XPoint:
    return XPoint.parse(f"/body/DocFragment[1]/body/div/p[{number}]/text().0")


@pytest.fixture
def book_locations() -> BookLocations:
    return CrossbillLocationBookLocationsService().open(MINIMAL_EPUB)


@pytest.fixture
def assigner(db_session: AsyncSession) -> ReadingSessionAssigner:
    recorder = ReadingSessionRecorder(
        ReadingSessionStore(db_session), minimum_reading_time=timedelta(minutes=2)
    )
    return ReadingSessionAssigner(recorder, BookRowLock(db_session), IDLE_GAP)


def shown(book_locations: BookLocations, page: int, at_minute: float) -> PageView:
    """The Page View from paragraph ``page`` to the next, shown for a minute."""
    xpoints = XPointRange(paragraph(page), paragraph(page + 1))
    offsets = book_locations.range_of(xpoints)
    assert offsets is not None
    return PageView(
        placement=Placement(xpoints, offsets),
        shown_at=STARTED + timedelta(minutes=at_minute),
        duration_ms=60_000,
    )


async def stored_sessions(db_session: AsyncSession) -> list[ReadingSessionORM]:
    rows = await db_session.scalars(
        select(ReadingSessionORM)
        .order_by(ReadingSessionORM.start_time)
        .execution_options(populate_existing=True)
    )
    return list(rows.all())


async def page_view_count(db_session: AsyncSession) -> int:
    return len((await db_session.scalars(select(PageViewORM.id))).all())


Write = Callable[..., Awaitable[None]]


@pytest.fixture
def write(
    db_session: AsyncSession,
    test_book: Book,
    assigner: ReadingSessionAssigner,
    book_locations: BookLocations,
) -> Write:
    """One Web Reader write, committed: each Page View given as ``(page, at_minute)``."""

    async def written(*page_views: tuple[int, float]) -> None:
        await assigner.assign_page_views(
            BookId(test_book.id),
            UserId(test_book.user_id),
            [shown(book_locations, page, at_minute) for page, at_minute in page_views],
        )
        await db_session.commit()

    return written


async def test_writes_extend_the_latest_reading_session_and_begin_a_new_one_after_the_idle_gap(
    db_session: AsyncSession, write: Write
) -> None:
    await write((1, 0))
    await write((3, 2), (2, 40))

    first, second = await stored_sessions(db_session)
    assert (as_aware(first.start_time), as_aware(first.end_time)) == (
        STARTED,
        STARTED + timedelta(minutes=3),
    )
    assert first.stop_xpoint == paragraph(3).to_string()
    assert as_aware(second.start_time) == STARTED + timedelta(minutes=40)
    assert second.stop_xpoint == paragraph(2).to_string()
    assert await page_view_count(db_session) == 3


async def test_a_late_page_view_is_refused_rather_than_stored(
    db_session: AsyncSession, write: Write
) -> None:
    await write((2, 60))

    await write((1, 0))

    (session,) = await stored_sessions(db_session)
    assert as_aware(session.start_time) == STARTED + timedelta(minutes=60)
    assert session.stop_xpoint == paragraph(2).to_string()
    assert await page_view_count(db_session) == 1
