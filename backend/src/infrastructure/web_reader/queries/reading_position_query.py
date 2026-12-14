"""Query adapter reading the Stop a book is resumed from."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import aliased

from src.application.web_reader.queries.reading_position import BookWithLatestStop, LatestStop
from src.domain.common.value_objects import XPoint
from src.domain.common.value_objects.ids import BookId, UserId
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.orm.reading_session_model import (
    ReadingSession as ReadingSessionORM,
)


class ReadingPositionQuery:
    """Reads the Stop of the reader's latest Reading Session of a book, from any device."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def book_with_latest_stop(
        self, book_id: BookId, user_id: UserId
    ) -> BookWithLatestStop | None:
        """Return the book and its latest Stop, or ``None`` if the user has no such book."""
        candidate = aliased(ReadingSessionORM)
        latest_reading_session_id = (
            select(candidate.id)
            .where(candidate.book_id == book_id.value, candidate.user_id == user_id.value)
            .order_by(candidate.end_time.desc(), candidate.id.desc())
            .limit(1)
            .scalar_subquery()
        )
        # The book drives the join so that a book never read still yields a row: no row
        # is the only answer for "no such book".
        result = await self.db.execute(
            select(
                BookORM.ebook_file,
                ReadingSessionORM.stop_xpoint,
                ReadingSessionORM.end_time,
                ReadingSessionORM.device_id,
            )
            .select_from(BookORM)
            .outerjoin(ReadingSessionORM, ReadingSessionORM.id == latest_reading_session_id)
            .where(BookORM.id == book_id.value, BookORM.user_id == user_id.value)
        )
        row = result.one_or_none()
        if row is None:
            return None
        # `stop_xpoint` is not nullable on its table, so a null one is the outer join's.
        latest_stop = (
            None
            if row.stop_xpoint is None
            else LatestStop(
                xpoint=XPoint.parse(row.stop_xpoint),
                ended_at=row.end_time,
                device_id=row.device_id,
            )
        )
        return BookWithLatestStop(ebook_file=row.ebook_file, latest_stop=latest_stop)
