"""Query adapter for a book's aggregated reading statistics.

The adapter gathers what the statistics are computed from -- the book's length,
the timespan of every Reading Session and what its Page Views add up to -- and hands them to
``ReadingStatisticsCalculator``, which owns what they mean. Nothing here decides
how far through a book an offset is, or how a span of days is counted.
"""

from collections.abc import Sequence
from datetime import date, tzinfo
from datetime import datetime as dt

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import CharacterOffset
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.services.reading_session_contribution import ReadingSessionContribution
from src.domain.reading.services.reading_statistics_calculator import (
    ReadingStatistics,
    ReadingStatisticsCalculator,
)
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.latest_reading_offset import latest_reading_offset_of
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.queries.page_view_spans import (
    fetch_page_view_totals_by_reading_session,
)

ReadingSessionRow = tuple[int, dt, dt]
BookRow = tuple[CharacterOffset, CharacterOffset | None]


class BookStatisticsQuery:
    """Serves the reading statistics from two targeted selects."""

    def __init__(
        self, db: AsyncSession, statistics_calculator: ReadingStatisticsCalculator
    ) -> None:
        self.db = db
        self.statistics_calculator = statistics_calculator

    async def get_statistics(
        self, book_id: BookId, user_id: UserId, today: date, zone: tzinfo
    ) -> ReadingStatistics | None:
        """Return the book's statistics, or ``None`` if the user has no such book."""
        book = await self._fetch_book(book_id, user_id)
        if book is None:
            return None
        total_characters, latest_reading_offset = book

        reading_session_filters = (
            ReadingSessionORM.book_id == book_id.value,
            ReadingSessionORM.user_id == user_id.value,
        )
        reading_sessions = await self._fetch_reading_sessions(reading_session_filters)
        totals = await fetch_page_view_totals_by_reading_session(self.db, *reading_session_filters)
        contributions = [
            ReadingSessionContribution(
                start_time=start_time,
                end_time=end_time,
                reading_time=totals[reading_session_id].reading_time,
                characters_read=totals[reading_session_id].read_text.characters,
            )
            for reading_session_id, start_time, end_time in reading_sessions
        ]

        return self.statistics_calculator.calculate(
            contributions=contributions,
            latest_reading_offset=latest_reading_offset,
            total_characters=total_characters,
            today=today,
            zone=zone,
        )

    async def _fetch_book(self, book_id: BookId, user_id: UserId) -> BookRow | None:
        """Load the book's length, and with it the proof that the user has the book."""
        stmt = select(
            BookORM.total_characters,
            latest_reading_offset_of(book_id.value, user_id.value),
        ).where(
            BookORM.id == book_id.value,
            BookORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).tuples().first()

    async def _fetch_reading_sessions(
        self, reading_session_filters: tuple[ColumnElement[bool], ...]
    ) -> Sequence[ReadingSessionRow]:
        """Load every Reading Session's id and timespan, oldest first.

        A column list rather than the ORM entity: ``ReadingSession.highlights``
        is ``lazy="selectin"`` and the statistics render none of them.
        """
        stmt = (
            select(
                ReadingSessionORM.id,
                ReadingSessionORM.start_time,
                ReadingSessionORM.end_time,
            )
            .where(*reading_session_filters)
            .order_by(ReadingSessionORM.start_time)
        )
        return (await self.db.execute(stmt)).tuples().all()
