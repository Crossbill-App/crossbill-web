"""Query adapter for a book's Reading Session list.

Every column the view renders comes from Postgres. The adapter reaches for
``LabelResolutionService`` and ``PageViewTotals`` to reuse the label rule, the
pages-read rule and the Reading Time rule rather than re-encode them in SQL.
"""

from collections import defaultdict
from collections.abc import Mapping, Sequence

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload

from src.application.reading.queries.reading_sessions import (
    PaginatedReadingSessions,
    ReadingSessionHighlightView,
    ReadingSessionView,
)
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.services.read_text import PageViewTotals
from src.infrastructure.common.queries.row_mappers import label_view
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.highlight_order import BOOK_ORDER
from src.infrastructure.reading.orm.associations import reading_session_highlights
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.queries.page_view_spans import (
    fetch_page_view_totals_by_reading_session,
)


class ReadingSessionQuery:
    """Serves the Reading Session list from targeted selects."""

    def __init__(
        self,
        db: AsyncSession,
        label_resolution_service: LabelResolutionService,
    ) -> None:
        self.db = db
        self.label_resolution_service = label_resolution_service

    async def list_for_book(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> PaginatedReadingSessions | None:
        """Return a page of Reading Sessions newest first, or ``None`` for a book the user lacks."""
        if not await self._book_exists(book_id, user_id):
            return None

        reading_sessions = await self._fetch_reading_sessions(book_id, user_id, limit, offset)
        total = await self._count_reading_sessions(book_id, user_id)
        labels = await self.label_resolution_service.resolve_for_book(user_id, book_id)
        reading_session_ids = [row.id for row in reading_sessions]
        highlights = await self._fetch_highlights_by_reading_session(
            reading_session_ids, user_id, labels
        )
        totals = await self._fetch_page_view_totals(reading_session_ids, user_id)

        return PaginatedReadingSessions(
            reading_sessions=tuple(
                _reading_session_view(row, totals[row.id], highlights.get(row.id, ()))
                for row in reading_sessions
            ),
            total=total,
        )

    async def _fetch_page_view_totals(
        self, reading_session_ids: list[int], user_id: UserId
    ) -> Mapping[int, PageViewTotals]:
        if not reading_session_ids:
            return {}
        return await fetch_page_view_totals_by_reading_session(
            self.db,
            ReadingSessionORM.id.in_(reading_session_ids),
            ReadingSessionORM.user_id == user_id.value,
        )

    async def _book_exists(self, book_id: BookId, user_id: UserId) -> bool:
        """Say whether the user has this book at all; the list is empty either way."""
        stmt = select(BookORM.id).where(
            BookORM.id == book_id.value,
            BookORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).first() is not None

    async def _fetch_reading_sessions(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> Sequence[ReadingSessionORM]:
        """Load one page of the book's Reading Sessions, newest first."""
        stmt = (
            select(ReadingSessionORM)
            # ReadingSession.highlights is lazy="selectin"; the view loads them
            # itself, scoped to the user and to live rows.
            .options(noload(ReadingSessionORM.highlights))
            .where(
                ReadingSessionORM.book_id == book_id.value,
                ReadingSessionORM.user_id == user_id.value,
            )
            .order_by(ReadingSessionORM.start_time.desc())
            .offset(offset)
            .limit(limit)
        )
        return (await self.db.execute(stmt)).scalars().all()

    async def _count_reading_sessions(self, book_id: BookId, user_id: UserId) -> int:
        """Count the book's Reading Sessions, ignoring the page window."""
        stmt = select(func.count(ReadingSessionORM.id)).where(
            ReadingSessionORM.book_id == book_id.value,
            ReadingSessionORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).scalar() or 0

    async def _fetch_highlights_by_reading_session(
        self,
        reading_session_ids: list[int],
        user_id: UserId,
        labels: dict[str, str],
    ) -> dict[int, tuple[ReadingSessionHighlightView, ...]]:
        """Load the live highlights of each Reading Session, in the order they sit in the book."""
        if not reading_session_ids:
            return {}

        stmt = (
            select(reading_session_highlights.c.reading_session_id, HighlightORM)
            .join(HighlightORM, reading_session_highlights.c.highlight_id == HighlightORM.id)
            .options(
                # Both are lazy="selectin", and this list renders neither.
                noload(HighlightORM.tags),
                noload(HighlightORM.reading_sessions),
            )
            .where(
                reading_session_highlights.c.reading_session_id.in_(reading_session_ids),
                HighlightORM.user_id == user_id.value,
                HighlightORM.deleted_at.is_(None),
            )
            .order_by(*BOOK_ORDER)
        )
        rows = (await self.db.execute(stmt)).all()

        grouped: dict[int, list[HighlightORM]] = defaultdict(list)
        for reading_session_id, highlight in rows:
            grouped[reading_session_id].append(highlight)

        return {
            reading_session_id: tuple(_highlight_view(row, labels) for row in highlights)
            for reading_session_id, highlights in grouped.items()
        }


def _reading_session_view(
    row: ReadingSessionORM,
    totals: PageViewTotals,
    highlights: tuple[ReadingSessionHighlightView, ...],
) -> ReadingSessionView:
    return ReadingSessionView(
        id=row.id,
        book_id=row.book_id,
        device_id=row.device_id,
        content_hash=row.content_hash,
        start_time=row.start_time,
        end_time=row.end_time,
        reading_time=totals.reading_time,
        pages_read=totals.read_text.pages,
        standard_page_ranges=totals.read_text.standard_page_ranges,
        created_at=row.created_at,
        highlights=highlights,
    )


def _highlight_view(row: HighlightORM, labels: dict[str, str]) -> ReadingSessionHighlightView:
    """Map a Reading Session's highlight row to the view DTO."""
    return ReadingSessionHighlightView(
        id=row.id,
        book_id=row.book_id,
        chapter_id=row.chapter_id,
        text=row.text,
        datetime=row.datetime,
        label=label_view(row.color, labels),
        withheld=row.withheld_at is not None,
        starred=row.starred_at is not None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
