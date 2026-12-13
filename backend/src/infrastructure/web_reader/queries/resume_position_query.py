"""Query adapter reading the two stored places a book can be resumed from."""

from typing import Any

from sqlalchemy import Row, Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.web_reader.queries.resume_position import (
    BrowserPosition,
    EreaderStop,
    ResumeCandidates,
)
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.value_objects import XPoint
from src.domain.common.value_objects.ids import BookId, UserId
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.orm.reading_session_model import (
    ReadingSession as ReadingSessionORM,
)
from src.infrastructure.web_reader.orm.web_reading_position_model import (
    WebReadingPosition as WebReadingPositionORM,
)


class ResumePositionQuery:
    """Reads the browser's stored position and the Stop of the latest Reading Session from
    KOReader."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def resume_candidates(self, book_id: BookId, user_id: UserId) -> ResumeCandidates | None:
        """Return the book's stored places, or ``None`` if the user has no such book."""
        result = await self.db.execute(_browser_row(book_id, user_id))
        row = result.one_or_none()
        if row is None:
            return None
        return ResumeCandidates(
            ebook_file=row.ebook_file,
            browser=_browser_position(row),
            ereader=await self._ereader_stop(book_id, user_id),
        )

    async def _ereader_stop(self, book_id: BookId, user_id: UserId) -> EreaderStop | None:
        result = await self.db.execute(_ereader_row(book_id, user_id))
        row = result.one_or_none()
        if row is None:
            return None
        return EreaderStop(xpoint=XPoint.parse(row.stop_xpoint), ended_at=row.end_time)


def _browser_position(row: Row[Any]) -> BrowserPosition | None:
    # `recorded_at` is not nullable on the row, so a null one is the outer join's.
    if row.recorded_at is None:
        return None
    return BrowserPosition(locator=row.locator, recorded_at=row.recorded_at)


# `Select[Any]`, not the named columns: a Row's attributes are `Any` whichever is
# declared, and naming them would claim the ones the outer join can null are not.
def _browser_row(book_id: BookId, user_id: UserId) -> Select[Any]:
    # The book is the driving table so that a book nobody has opened still yields
    # a row: an empty result is the only signal for "no such book", and a book
    # with nothing stored against it must not be answered with a 404.
    return (
        select(
            BookORM.ebook_file,
            WebReadingPositionORM.locator,
            WebReadingPositionORM.recorded_at,
        )
        .select_from(BookORM)
        .outerjoin(
            WebReadingPositionORM,
            and_(
                WebReadingPositionORM.book_id == BookORM.id,
                WebReadingPositionORM.user_id == user_id.value,
            ),
        )
        .where(BookORM.id == book_id.value, BookORM.user_id == user_id.value)
    )


def _ereader_row(book_id: BookId, user_id: UserId) -> Select[Any]:
    # Reading Sessions the web reader itself wrote are left out: one describes the same
    # moment as the position row beside it, but by the server's clock rather than
    # the reader's, so it would win ties it says nothing new about.
    return (
        select(ReadingSessionORM.stop_xpoint, ReadingSessionORM.end_time)
        .where(
            ReadingSessionORM.book_id == book_id.value,
            ReadingSessionORM.user_id == user_id.value,
            ReadingSessionORM.device_id != WEB_READER_DEVICE_ID,
        )
        .order_by(ReadingSessionORM.end_time.desc(), ReadingSessionORM.id.desc())
        .limit(1)
    )
