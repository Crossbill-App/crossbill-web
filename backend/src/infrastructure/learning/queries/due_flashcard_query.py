"""Query adapter for the queue of Due Flashcards.

The filter and the order restate two domain definitions in SQL, under the same
names: ``is_due`` (``src/domain/learning/services/due_flashcards.py``) and
``FlashcardSchedule.retrievability_key``. A test pins the queue to both.
"""

from dataclasses import asdict
from datetime import datetime
from typing import Any

from sqlalchemy import ColumnElement, Row, Select, and_, case, func, literal, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.learning.queries.due_flashcards import (
    BooksWithDueFlashcards,
    BookWithDueFlashcardsView,
    FlashcardInContextView,
    PaginatedFlashcardsInContext,
)
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.learning.value_objects.flashcard_status import FlashcardStatus
from src.infrastructure.common.queries.row_mappers import flashcard_ref
from src.infrastructure.common.sql import is_postgres
from src.infrastructure.learning.mappers.flashcard_mapper import schedule_from_row
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.notes.orm.note_model import Note as NoteORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM

_UNIX_EPOCH_JULIAN_DAY = 2440587.5
_SECONDS_PER_DAY = 86400.0


class DueFlashcardQuery:
    """Serves the Due Flashcard queue from one ordered select and a count."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_due(
        self, user_id: UserId, now: datetime, book_id: BookId | None, limit: int, offset: int
    ) -> PaginatedFlashcardsInContext:
        """Return a page of the queue as it stands at ``now``."""
        filters = [FlashcardORM.user_id == user_id.value, *_is_due(now)]
        if book_id is not None:
            filters.append(FlashcardORM.book_id == book_id.value)
        page = (
            self._in_queue_order(_flashcards_in_context(filters), now).offset(offset).limit(limit)
        )
        rows = (await self.db.execute(page)).all()
        total = await self.db.scalar(select(func.count(FlashcardORM.id)).where(*filters))
        return PaginatedFlashcardsInContext(
            flashcards=tuple(_flashcard_in_context_view(row) for row in rows), total=total or 0
        )

    async def list_books_with_due(self, user_id: UserId, now: datetime) -> BooksWithDueFlashcards:
        """Return the books with a flashcard due at ``now``, the one with most first."""
        due_count = func.count(FlashcardORM.id)
        query = (
            select(BookORM.id, BookORM.title, BookORM.cover_file, BookORM.cover_blurhash, due_count)
            .join(FlashcardORM, FlashcardORM.book_id == BookORM.id)
            .where(FlashcardORM.user_id == user_id.value, *_is_due(now))
            .group_by(BookORM.id)
            .order_by(due_count.desc(), BookORM.title, BookORM.id)
        )
        rows = (await self.db.execute(query)).tuples().all()
        return BooksWithDueFlashcards(
            books=tuple(
                BookWithDueFlashcardsView(
                    id=book_id, title=title, cover_file=cover_file, cover_blurhash=cover_blurhash
                )
                for book_id, title, cover_file, cover_blurhash, _ in rows
            ),
            total=sum(count for *_, count in rows),
        )

    async def list_active_in_book(
        self, user_id: UserId, book_id: BookId, now: datetime
    ) -> tuple[FlashcardInContextView, ...]:
        """Return every active flashcard of the book in queue order, those not yet due included."""
        filters = [
            FlashcardORM.user_id == user_id.value,
            FlashcardORM.book_id == book_id.value,
            FlashcardORM.status == FlashcardStatus.ACTIVE.value,
        ]
        query = self._in_queue_order(_flashcards_in_context(filters), now)
        rows = (await self.db.execute(query)).all()
        return tuple(_flashcard_in_context_view(row) for row in rows)

    def _in_queue_order(self, query: Select[Any], now: datetime) -> Select[Any]:
        due_by_now = FlashcardORM.due <= now
        return query.order_by(
            case((FlashcardORM.due.is_(None), 2), (due_by_now, 0), else_=1),
            case((due_by_now, self._retrievability_key(now))).desc(),
            FlashcardORM.due,
            FlashcardORM.book_id,
            case((ChapterORM.chapter_number.is_(None), 1), else_=0),
            ChapterORM.chapter_number,
            FlashcardORM.created_at,
            FlashcardORM.id,
        )

    def _retrievability_key(self, now: datetime) -> ColumnElement[Any]:
        elapsed = literal(now.timestamp()) - self._last_review_epoch_seconds()
        return elapsed / FlashcardORM.stability

    def _last_review_epoch_seconds(self) -> ColumnElement[Any]:
        if is_postgres(self.db):
            return func.extract("epoch", FlashcardORM.last_review)
        return (
            func.julianday(FlashcardORM.last_review) - _UNIX_EPOCH_JULIAN_DAY
        ) * _SECONDS_PER_DAY


def _flashcards_in_context(filters: list[ColumnElement[bool]]) -> Select[Any]:
    return (
        select(FlashcardORM, BookORM.title, ChapterORM.name, HighlightORM.text, NoteORM.title)
        .join(BookORM, BookORM.id == FlashcardORM.book_id)
        .outerjoin(
            HighlightORM,
            and_(
                HighlightORM.id == FlashcardORM.highlight_id,
                HighlightORM.deleted_at.is_(None),
            ),
        )
        .outerjoin(
            ChapterORM,
            ChapterORM.id == func.coalesce(FlashcardORM.chapter_id, HighlightORM.chapter_id),
        )
        .outerjoin(NoteORM, NoteORM.id == FlashcardORM.note_id)
        .where(*filters)
    )


def _is_due(now: datetime) -> list[ColumnElement[bool]]:
    return [
        FlashcardORM.status == FlashcardStatus.ACTIVE.value,
        or_(FlashcardORM.due.is_(None), FlashcardORM.due <= now),
    ]


def _flashcard_in_context_view(row: Row[Any]) -> FlashcardInContextView:
    flashcard, book_title, chapter_name, highlight_text, note_title = row
    return FlashcardInContextView(
        **asdict(flashcard_ref(flashcard)),
        book_title=book_title,
        chapter_name=chapter_name,
        highlight_text=highlight_text,
        note_title=note_title,
        schedule=schedule_from_row(flashcard),
    )
