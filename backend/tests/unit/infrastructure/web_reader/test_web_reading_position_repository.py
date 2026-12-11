"""The one statement a position write is, and what it guarantees under a race.

Tested here rather than through an endpoint because the guarantee is about two
requests arriving at once, and the API tier shares one database session across a
test -- two real requests in flight would be two coroutines fighting over one
connection, which is a different bug from the one under test.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    UserId,
    XPoint,
)
from src.domain.web_reader.entities.web_reading_position import WebReadingPosition
from src.infrastructure.web_reader.orm.web_reading_position_model import (
    WebReadingPosition as WebReadingPositionORM,
)
from src.infrastructure.web_reader.repositories.web_reading_position_repository import (
    WebReadingPositionRepository,
)
from src.models import Book, User
from tests.conftest import create_test_book

FIRST = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
READER = UserId(1)
OTHER_READER = UserId(2)


@pytest.fixture
async def book(db_session: AsyncSession) -> Book:
    return await create_test_book(db_session=db_session, user_id=1, title="Raced Book")


@pytest.fixture
def positions(db_session: AsyncSession) -> WebReadingPositionRepository:
    return WebReadingPositionRepository(db_session)


def a_position(
    book: Book,
    at: datetime,
    page: int = 1,
    observed: datetime | None = None,
    reader: UserId = READER,
) -> WebReadingPosition:
    """A position distinguishable by ``page`` in every column that moves.

    ``at`` is when the write arrives and ``observed`` when the reader was there;
    they are the same instant unless a test pulls them apart, which is how the
    two-tab race is written down.
    """
    return WebReadingPosition.create(
        user_id=reader,
        book_id=BookId(book.id),
        locator={"href": "OEBPS/chapter1.xhtml", "type": "x", "locations": {"position": page}},
        xpoint=XPoint.parse(f"/body/DocFragment[{page}]/body/div[1]/p[1]"),
        written_at=at,
        recorded_at=observed or at,
        offset=CharacterOffset(page),
    )


async def row_count(db_session: AsyncSession) -> int:
    return (await db_session.execute(select(func.count(WebReadingPositionORM.id)))).scalar_one()


async def stored_for(
    positions: WebReadingPositionRepository, book: Book, reader: UserId = READER
) -> WebReadingPosition:
    found = await positions.find_for_book(BookId(book.id), reader)
    assert found is not None
    return found


def assert_is_page(position: WebReadingPosition, page: int) -> None:
    assert position.offset == CharacterOffset(page)
    assert position.locator["locations"] == {"position": page}
    assert position.xpoint == XPoint.parse(f"/body/DocFragment[{page}]/body/div[1]/p[1]")


class TestRecordingAPosition:
    """One row per reader and book, however many writers there are."""

    async def test_the_first_write_creates_the_row(
        self, positions: WebReadingPositionRepository, book: Book, db_session: AsyncSession
    ) -> None:
        recorded = await positions.record(a_position(book, FIRST))

        assert recorded is not None
        assert_is_page(recorded, 1)
        assert await row_count(db_session) == 1
        assert_is_page(await stored_for(positions, book), 1)

    async def test_a_second_first_write_updates_rather_than_collides(
        self, positions: WebReadingPositionRepository, book: Book, db_session: AsyncSession
    ) -> None:
        """Two tabs opened together both find nothing stored and both go on to write.

        As a plain insert the second would be a unique-constraint violation -- a
        500 for the reader.
        """
        await positions.record(a_position(book, FIRST))

        second = await positions.record(a_position(book, FIRST + timedelta(seconds=1), page=2))

        assert second is not None
        assert_is_page(second, 2)
        assert await row_count(db_session) == 1

    async def test_a_write_that_is_not_later_than_the_stored_one_changes_nothing(
        self, positions: WebReadingPositionRepository, book: Book
    ) -> None:
        """``None`` rather than an exception: the caller answers with what is stored."""
        await positions.record(a_position(book, FIRST, page=9))

        overtaken = await positions.record(
            a_position(book, FIRST, page=1, observed=FIRST + timedelta(hours=1))
        )

        assert overtaken is None
        assert_is_page(await stored_for(positions, book), 9)

    async def test_another_readers_place_in_the_same_book_is_untouched(
        self, positions: WebReadingPositionRepository, book: Book, db_session: AsyncSession
    ) -> None:
        db_session.add(User(id=OTHER_READER.value, email="other@test.com"))
        await db_session.commit()
        await positions.record(a_position(book, FIRST, page=9, reader=OTHER_READER))

        await positions.record(a_position(book, FIRST + timedelta(minutes=1), page=1))

        assert_is_page(await stored_for(positions, book, OTHER_READER), 9)
        assert_is_page(await stored_for(positions, book), 1)
        assert await row_count(db_session) == 2


class TestWhetherAWriteMovesThePosition:
    """Arrival says whether a write lands; the reader's clock says whether it moves."""

    async def test_a_write_carrying_an_older_sighting_lands_without_moving_anything(
        self, positions: WebReadingPositionRepository, book: Book
    ) -> None:
        """A tab idling on page 1 is closed while another has read on to page 9.

        Its write arrives last carrying an hour-old sighting. It lands, as the
        latest arrival, and must not put page 1 back.
        """
        await positions.record(a_position(book, FIRST + timedelta(hours=1), page=9))

        arrival = FIRST + timedelta(hours=2)
        stale = await positions.record(a_position(book, arrival, page=1, observed=FIRST))

        assert stale is not None
        assert stale.updated_at == arrival
        assert_is_page(stale, 9)
        assert_is_page(await stored_for(positions, book), 9)

    async def test_a_newer_sighting_moves_the_position(
        self, positions: WebReadingPositionRepository, book: Book
    ) -> None:
        """Paired with the test above: a rule that never moved anything would pass that."""
        await positions.record(a_position(book, FIRST, page=1))

        moved = await positions.record(a_position(book, FIRST + timedelta(minutes=1), page=9))

        assert moved is not None
        assert_is_page(moved, 9)
        assert_is_page(await stored_for(positions, book), 9)

    async def test_a_sighting_tied_with_the_stored_one_moves_the_position(
        self, positions: WebReadingPositionRepository, book: Book
    ) -> None:
        """A tie carries no information on the reader's clock, so arrival decides."""
        await positions.record(a_position(book, FIRST, page=1))

        tied = await positions.record(
            a_position(book, FIRST + timedelta(minutes=1), page=7, observed=FIRST)
        )

        assert tied is not None
        assert_is_page(tied, 7)
        assert_is_page(await stored_for(positions, book), 7)
