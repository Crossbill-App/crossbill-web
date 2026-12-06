"""Query adapter for a book's reading-session list.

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
    ReadingSessionPageView,
    ReadingSessionView,
    SessionHighlightView,
)
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.services.highlight_style_resolver import ResolvedLabel
from src.domain.reading.services.read_text import PageViewTotals
from src.infrastructure.common.queries.row_mappers import label_view
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.highlight_order import BOOK_ORDER
from src.infrastructure.reading.orm.associations import reading_session_highlights
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.queries.page_view_spans import fetch_page_view_totals_by_session


class ReadingSessionQuery:
    """Serves the reading-session list from targeted selects."""

    def __init__(
        self,
        db: AsyncSession,
        label_resolution_service: LabelResolutionService,
    ) -> None:
        self.db = db
        self.label_resolution_service = label_resolution_service

    async def list_for_book(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> ReadingSessionPageView | None:
        """Return a page of sessions newest first, or ``None`` if the user has no such book."""
        if not await self._book_exists(book_id, user_id):
            return None

        sessions = await self._fetch_sessions(book_id, user_id, limit, offset)
        total = await self._count_sessions(book_id, user_id)
        labels = await self.label_resolution_service.resolve_for_book(user_id, book_id)
        session_ids = [row.id for row in sessions]
        highlights = await self._fetch_highlights_by_session(session_ids, user_id, labels)
        totals = await self._fetch_page_view_totals(session_ids, user_id)

        return ReadingSessionPageView(
            sessions=tuple(
                _session_view(row, totals[row.id], highlights.get(row.id, ())) for row in sessions
            ),
            total=total,
        )

    async def _fetch_page_view_totals(
        self, session_ids: list[int], user_id: UserId
    ) -> Mapping[int, PageViewTotals]:
        if not session_ids:
            return {}
        return await fetch_page_view_totals_by_session(
            self.db,
            ReadingSessionORM.id.in_(session_ids),
            ReadingSessionORM.user_id == user_id.value,
        )

    async def _book_exists(self, book_id: BookId, user_id: UserId) -> bool:
        """Say whether the user has this book at all; the list is empty either way."""
        stmt = select(BookORM.id).where(
            BookORM.id == book_id.value,
            BookORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).first() is not None

    async def _fetch_sessions(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> Sequence[ReadingSessionORM]:
        """Load one page of the book's sessions, newest first."""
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

    async def _count_sessions(self, book_id: BookId, user_id: UserId) -> int:
        """Count the book's sessions, ignoring the page window."""
        stmt = select(func.count(ReadingSessionORM.id)).where(
            ReadingSessionORM.book_id == book_id.value,
            ReadingSessionORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).scalar() or 0

    async def _fetch_highlights_by_session(
        self,
        session_ids: list[int],
        user_id: UserId,
        labels: dict[int, ResolvedLabel],
    ) -> dict[int, tuple[SessionHighlightView, ...]]:
        """Load the live highlights of each session, in the order they sit in the book."""
        if not session_ids:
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
                reading_session_highlights.c.reading_session_id.in_(session_ids),
                HighlightORM.user_id == user_id.value,
                HighlightORM.deleted_at.is_(None),
            )
            .order_by(*BOOK_ORDER)
        )
        rows = (await self.db.execute(stmt)).all()

        grouped: dict[int, list[HighlightORM]] = defaultdict(list)
        for session_id, highlight in rows:
            grouped[session_id].append(highlight)

        return {
            session_id: tuple(_highlight_view(row, labels) for row in highlights)
            for session_id, highlights in grouped.items()
        }


def _session_view(
    row: ReadingSessionORM, totals: PageViewTotals, highlights: tuple[SessionHighlightView, ...]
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
        read_ranges=totals.read_text.page_ranges,
        created_at=row.created_at,
        highlights=highlights,
    )


def _highlight_view(row: HighlightORM, labels: dict[int, ResolvedLabel]) -> SessionHighlightView:
    """Map a session's highlight row to the view DTO."""
    return SessionHighlightView(
        id=row.id,
        book_id=row.book_id,
        chapter_id=row.chapter_id,
        text=row.text,
        page=row.page,
        datetime=row.datetime,
        label=label_view(row.highlight_style_id, labels),
        removed_from_devices=row.removed_from_devices_at is not None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
