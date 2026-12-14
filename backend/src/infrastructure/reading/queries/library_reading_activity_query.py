"""Query adapter for the reader's whole library on one activity grid.

Gathers the Reading Sessions a grid could be drawn from, hands them to the two
calculators, and names the books that ended up on it. Nothing here decides which
day a Reading Session belongs to, how dark a square is, or what a streak means.
"""

from collections.abc import Collection, Sequence
from datetime import date, timedelta, tzinfo
from datetime import datetime as dt

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.queries.library_reading_activity import (
    ActivityBookView,
    LibraryReadingActivityView,
)
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.services.library_reading_activity_calculator import (
    LibraryReadingActivityCalculator,
)
from src.domain.reading.services.library_reading_statistics_calculator import (
    LibraryReadingStatisticsCalculator,
)
from src.domain.reading.services.reading_activity_calculator import ACTIVITY_WINDOW_DAYS
from src.domain.reading.services.reading_session_contribution import (
    ReadingSessionContribution,
    day_in,
)
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.queries.page_view_spans import (
    fetch_page_view_totals_by_reading_session,
)

ReadingSessionRow = tuple[int, int, dt, dt]

DATE_LINE_SLACK = timedelta(days=1)
"""A day either side of the bound, so no timezone can put a Reading Session outside it."""


class LibraryReadingActivityQuery:
    """Serves the library-wide activity grid from four targeted selects."""

    def __init__(
        self,
        db: AsyncSession,
        activity_calculator: LibraryReadingActivityCalculator,
        statistics_calculator: LibraryReadingStatisticsCalculator,
    ) -> None:
        self.db = db
        self.activity_calculator = activity_calculator
        self.statistics_calculator = statistics_calculator

    async def get_activity(
        self, user_id: UserId, today: date, zone: tzinfo
    ) -> LibraryReadingActivityView | None:
        """Return the reader's activity grid, or ``None`` when there is none to draw."""
        last_read = await self._fetch_last_reading_session_start(user_id)
        if last_read is None:
            return None

        since = self._earliest_of_interest(day_in(last_read, zone), today)
        reading_session_filters = (
            ReadingSessionORM.user_id == user_id.value,
            ReadingSessionORM.start_time >= dt.combine(since, dt.min.time()),
        )
        totals = await fetch_page_view_totals_by_reading_session(self.db, *reading_session_filters)
        contributions_by_book: dict[BookId, list[ReadingSessionContribution]] = {}
        rows = await self._fetch_reading_sessions(reading_session_filters)
        for reading_session_id, book_id, start_time, end_time in rows:
            contributions_by_book.setdefault(BookId(book_id), []).append(
                ReadingSessionContribution(
                    start_time=start_time,
                    end_time=end_time,
                    reading_time=totals[reading_session_id].reading_time,
                    characters_read=totals[reading_session_id].read_text.characters,
                )
            )

        activity = self.activity_calculator.calculate(contributions_by_book, today, zone)
        if activity is None:
            return None

        statistics = self.statistics_calculator.calculate(
            contributions_by_book, activity, today, zone
        )
        books = await self._fetch_books(
            user_id, {book_id for day in activity.days for book_id in day.book_ids}
        )
        return LibraryReadingActivityView(activity=activity, statistics=statistics, books=books)

    def _earliest_of_interest(self, last_read: date, today: date) -> date:
        """The first day a Reading Session could still land on the grid.

        A bound, not the window: which day the grid ends on stays the
        calculator's to decide, from the Reading Sessions this lets through.
        """
        return min(last_read, today) - timedelta(days=ACTIVITY_WINDOW_DAYS - 1) - DATE_LINE_SLACK

    async def _fetch_last_reading_session_start(self, user_id: UserId) -> dt | None:
        """When the reader last sat down, or ``None`` if they never have.

        Asked on its own because it is all the window's end depends on, and it
        costs one row rather than a decade of them.
        """
        stmt = select(func.max(ReadingSessionORM.start_time)).where(
            ReadingSessionORM.user_id == user_id.value
        )
        return (await self.db.execute(stmt)).scalar_one_or_none()

    async def _fetch_reading_sessions(
        self, reading_session_filters: tuple[ColumnElement[bool], ...]
    ) -> Sequence[ReadingSessionRow]:
        """Load the Reading Sessions matching ``reading_session_filters``, each with its book.

        A column list rather than the ORM entity: ``ReadingSession.highlights``
        is ``lazy="selectin"`` and the grid renders none of them.
        """
        stmt = (
            select(
                ReadingSessionORM.id,
                ReadingSessionORM.book_id,
                ReadingSessionORM.start_time,
                ReadingSessionORM.end_time,
            )
            .where(*reading_session_filters)
            .order_by(ReadingSessionORM.start_time)
        )
        return (await self.db.execute(stmt)).tuples().all()

    async def _fetch_books(
        self, user_id: UserId, book_ids: Collection[BookId]
    ) -> tuple[ActivityBookView, ...]:
        """Name the books the grid drew, and only those, alphabetically.

        Scoped by user as well as by id, so every select here is filtered the
        same way rather than only the first.
        """
        if not book_ids:
            return ()

        stmt = (
            select(BookORM.id, BookORM.title)
            .where(
                BookORM.id.in_([book_id.value for book_id in book_ids]),
                BookORM.user_id == user_id.value,
            )
            .order_by(BookORM.title)
        )
        rows = (await self.db.execute(stmt)).tuples().all()
        return tuple(ActivityBookView(id=BookId(book_id), title=title) for book_id, title in rows)
