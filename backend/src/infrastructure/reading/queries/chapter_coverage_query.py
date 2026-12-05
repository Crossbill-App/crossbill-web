"""Query adapter for Chapter Coverage.

The adapter selects the chapters' offsets and every Page View of the book;
``measure_chapter_coverage`` decides what they add up to.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.character_offset import CharacterRange
from src.domain.common.value_objects.ids import BookId, ChapterId, UserId
from src.domain.reading.services.chapter_coverage import (
    ChapterCoverage,
    ChapterText,
    measure_chapter_coverage,
)
from src.domain.reading.services.read_text import PageViewSpan
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM
from src.infrastructure.reading.queries.page_view_spans import fetch_page_view_spans


class ChapterCoverageQuery:
    """Serves Chapter Coverage from two targeted selects."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def get_chapter_coverage(
        self, book_id: BookId, user_id: UserId
    ) -> tuple[ChapterCoverage, ...]:
        """Return the coverage of every chapter of a user's book, in TOC order."""
        return measure_chapter_coverage(
            await self._fetch_chapter_texts(book_id, user_id),
            await self._fetch_page_view_spans(book_id, user_id),
        )

    async def _fetch_chapter_texts(self, book_id: BookId, user_id: UserId) -> list[ChapterText]:
        stmt = (
            select(ChapterORM.id, ChapterORM.start_offset, ChapterORM.end_offset)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(BookORM.id == book_id.value, BookORM.user_id == user_id.value)
            .order_by(ChapterORM.chapter_number.nulls_last(), ChapterORM.id)
        )
        rows = (await self.db.execute(stmt)).all()
        return [
            ChapterText(ChapterId(row.id), CharacterRange(row.start_offset, row.end_offset))
            for row in rows
        ]

    async def _fetch_page_view_spans(self, book_id: BookId, user_id: UserId) -> list[PageViewSpan]:
        by_session = await fetch_page_view_spans(
            self.db,
            ReadingSessionORM.book_id == book_id.value,
            ReadingSessionORM.user_id == user_id.value,
        )
        return [span for spans in by_session.values() for span in spans]
