"""Query adapter for the two book-list views.

Rows map straight to view DTOs. The old path came out of the repository as
``list[tuple[Book, int, int]]``: every row was hydrated into a ``Book``
aggregate -- value objects, invariant checks and all -- so that a list could
render a dozen columns. Queries select, join, filter, order and group; they
never decide anything.
"""

from typing import Any

from sqlalchemy import ColumnElement, Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import noload

from src.application.library.queries.book_list import (
    BookListCriteria,
    BookSort,
    BookWithCountsView,
    PaginatedBookList,
    SortOrder,
)
from src.domain.common.value_objects.ids import UserId
from src.domain.library.entities.book import ReadingStage
from src.domain.notes.entities.note import UNCOUNTED_NOTE_KINDS
from src.infrastructure.common.sql import LIKE_ESCAPE_CHAR, escape_like_pattern
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.notes.orm.associations import note_books
from src.infrastructure.notes.orm.note_model import Note as NoteORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


def _book_rows() -> Select[tuple[BookORM, int, int, int]]:
    """Select a book row with its highlight, flashcard and note counts.

    Built per call rather than held as a module constant: ``noload`` resolves
    the relationship eagerly, which would configure the ORM mappers while this
    module is still being imported, before every model is registered.

    Both lists render most of the book row, so the whole entity is selected
    rather than a column list. ``Book.tag_groups`` is ``lazy="selectin"``, which
    would otherwise cost an extra round trip per page for data neither list
    shows.
    """
    highlight_count = (
        select(func.count(HighlightORM.id))
        .where(
            HighlightORM.book_id == BookORM.id,
            HighlightORM.deleted_at.is_(None),
        )
        .correlate(BookORM)
        .scalar_subquery()
        .label("highlight_count")
    )
    flashcard_count = (
        select(func.count(FlashcardORM.id))
        .where(FlashcardORM.book_id == BookORM.id)
        .correlate(BookORM)
        .scalar_subquery()
        .label("flashcard_count")
    )
    note_count = (
        select(func.count(NoteORM.id))
        .join(note_books, note_books.c.note_id == NoteORM.id)
        .where(
            note_books.c.book_id == BookORM.id,
            NoteORM.user_id == BookORM.user_id,
            _note_counts(),
        )
        .correlate(BookORM)
        .scalar_subquery()
        .label("note_count")
    )
    return select(BookORM, highlight_count, flashcard_count, note_count).options(
        noload(BookORM.tag_groups)
    )


def _note_counts() -> ColumnElement[bool]:
    """Whether a note kind is one the counts include.

    Spelled as an explicit null check because ``NOT IN`` yields null, not true,
    for a note whose kind was never set.
    """
    excluded = [kind.value for kind in UNCOUNTED_NOTE_KINDS]
    return or_(NoteORM.kind.is_(None), NoteORM.kind.not_in(excluded))


class BookListQuery:
    """Serves the book-list read models from purpose-built selects."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_books(
        self,
        user_id: UserId,
        offset: int,
        limit: int,
        criteria: BookListCriteria,
    ) -> PaginatedBookList:
        """Return a page of the user's books that meet the criteria, plus the total."""
        filters = _filters(user_id, criteria)

        total_stmt = select(func.count(BookORM.id)).where(*filters)
        total = (await self.db.execute(total_stmt)).scalar() or 0

        stmt = (
            _book_rows()
            .where(*filters)
            .order_by(*_ordering(criteria.sort, criteria.order))
            .offset(offset)
            .limit(limit)
        )
        return PaginatedBookList(books=await self._fetch(stmt), total=total)

    async def list_ids(self, user_id: UserId) -> frozenset[int]:
        """Return the ids of all the user's books."""
        ids = await self.db.scalars(select(BookORM.id).where(BookORM.user_id == user_id.value))
        return frozenset(ids)

    async def list_recent(self, user_id: UserId, limit: int) -> tuple[BookWithCountsView, ...]:
        """Return the books last viewed or synced, most recent first."""
        stmt = (
            _book_rows()
            .where(BookORM.user_id == user_id.value, BookORM.last_active.isnot(None))
            .order_by(BookORM.last_active.desc())
            .limit(limit)
        )
        return await self._fetch(stmt)

    async def _fetch(
        self, stmt: Select[tuple[BookORM, int, int, int]]
    ) -> tuple[BookWithCountsView, ...]:
        """Run a book-row select and map every row to its view DTO."""
        rows = (await self.db.execute(stmt)).all()
        return tuple(
            _book_view(book, highlight_count, flashcard_count, note_count)
            for book, highlight_count, flashcard_count, note_count in rows
        )


def _filters(user_id: UserId, criteria: BookListCriteria) -> list[ColumnElement[bool]]:
    """Build the predicates shared by the page query and its total count."""
    filters: list[ColumnElement[bool]] = [BookORM.user_id == user_id.value]

    if criteria.search_text:
        pattern = f"%{escape_like_pattern(criteria.search_text)}%"
        filters.append(
            BookORM.title.ilike(pattern, escape=LIKE_ESCAPE_CHAR)
            | BookORM.authors.ilike(pattern, escape=LIKE_ESCAPE_CHAR)
        )

    if criteria.include_only_with_flashcards:
        filters.append(select(1).where(FlashcardORM.book_id == BookORM.id).exists())

    if criteria.reading_stages:
        # NULL is never IN a list, so a book with no stage needs its own test.
        named = [stage.value for stage in criteria.reading_stages if stage is not None]
        at_stage = BookORM.reading_stage.in_(named)
        filters.append(
            or_(at_stage, BookORM.reading_stage.is_(None))
            if None in criteria.reading_stages
            else at_stage
        )

    return filters


def _ordering(sort: BookSort, order: SortOrder) -> list[ColumnElement[Any]]:
    """Order by the chosen field, then by title and id so that paging is stable."""
    title = func.lower(BookORM.title)
    keys: dict[BookSort, ColumnElement[Any]] = {
        BookSort.TITLE: title,
        BookSort.AUTHOR: func.lower(BookORM.authors),
        BookSort.DATE_ADDED: BookORM.created_at.expression,
        BookSort.RECENT_ACTIVITY: BookORM.last_active.expression,
    }
    key = keys[sort]
    directed = key.desc() if order is SortOrder.DESC else key.asc()
    return [directed.nulls_last(), title, BookORM.id.asc()]


def _book_view(
    row: BookORM, highlight_count: int, flashcard_count: int, note_count: int
) -> BookWithCountsView:
    """Map a book row and its counts to the view DTO."""
    return BookWithCountsView(
        id=row.id,
        ereader_book_id=row.ereader_book_id,
        title=row.title,
        authors=row.authors,
        isbn=row.isbn,
        cover_file=row.cover_file,
        cover_blurhash=row.cover_blurhash,
        description=row.description,
        language=row.language,
        page_count=row.page_count,
        highlight_count=highlight_count,
        flashcard_count=flashcard_count,
        note_count=note_count,
        reading_stage=ReadingStage(row.reading_stage) if row.reading_stage else None,
        rating=row.rating,
        created_at=row.created_at,
        updated_at=row.updated_at,
        last_viewed=row.last_viewed,
        last_synced=row.last_synced,
    )
