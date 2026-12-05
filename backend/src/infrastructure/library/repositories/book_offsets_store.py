"""A book's offset rows, read and written by SQL that names only their columns.

The tables are declared here rather than taken from the ORM models so the updates
leave ``updated_at`` alone: the models bump it on every update, and recomputing an
offset is not an edit.
"""

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from sqlalchemy import (
    BindParameter,
    ColumnClause,
    Row,
    TableClause,
    bindparam,
    column,
    delete,
    select,
    table,
    update,
)
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.protocols.book_offsets_store import (
    BookFile,
    BookOffsetsUpdate,
    BookXPoints,
    PageViewId,
)
from src.domain.common.entity import EntityId
from src.domain.common.value_objects import (
    BookId,
    ChapterId,
    CharacterOffset,
    HighlightId,
    ReadingSessionId,
    UserId,
    WebReadingPositionId,
    XPoint,
    XPointRange,
)
from src.infrastructure.common.character_offset_type import (
    CharacterOffsetType,
    OffsetPair,
    offset_columns,
)


def _offset(name: str) -> ColumnClause[CharacterOffset]:
    return column(name, CharacterOffsetType)


def _new_offset(name: str) -> BindParameter[CharacterOffset]:
    return bindparam(name, type_=CharacterOffsetType)


_books = table(
    "books",
    column("id"),
    column("user_id"),
    column("ebook_file"),
    _offset("total_characters"),
    column("offsets_version"),
)
_chapters = table(
    "chapters",
    column("id"),
    column("book_id"),
    column("chapter_number"),
    column("start_xpoint"),
    _offset("start_offset"),
    _offset("end_offset"),
)
_positions = table(
    "web_reading_positions", column("id"), column("book_id"), column("xpoint"), _offset("offset")
)


def _spanning(name: str, owner: str, *more: ColumnClause[Any]) -> TableClause:
    return table(
        name,
        column("id"),
        column(owner),
        column("start_xpoint"),
        column("end_xpoint"),
        _offset("start_offset"),
        _offset("end_offset"),
        *more,
    )


_highlights = _spanning("highlights", "book_id", column("chapter_id"))
_sessions = _spanning("reading_sessions", "book_id")
_page_views = _spanning("page_views", "reading_session_id")


def _xpoint(stored: str | None) -> XPoint | None:
    return None if stored is None else XPoint.parse(stored)


def _xpoints(row: Row[Any]) -> XPointRange | None:
    if row.start_xpoint is None or row.end_xpoint is None:
        return None
    return XPointRange.parse(row.start_xpoint, row.end_xpoint)


def _pair_values(key: EntityId, pair: OffsetPair | None) -> dict[str, Any]:
    start, end = offset_columns(pair)
    return {"row_id": key.value, "new_start": start, "new_end": end}


class BookOffsetsStore:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def books_not_counted_by(self, rule_version: int) -> list[BookFile]:
        rows = await self.db.execute(
            select(_books.c.id, _books.c.user_id, _books.c.ebook_file)
            .where(_books.c.ebook_file.is_not(None))
            .where(_books.c.offsets_version.is_distinct_from(rule_version))
            .order_by(_books.c.id)
        )
        return [BookFile(BookId(row.id), UserId(row.user_id), row.ebook_file) for row in rows]

    async def xpoints_of(self, book_id: BookId) -> BookXPoints:
        page_views = await self.db.execute(
            select(_page_views.c.id, _page_views.c.start_xpoint, _page_views.c.end_xpoint)
            .join(_sessions, _sessions.c.id == _page_views.c.reading_session_id)
            .where(_sessions.c.book_id == book_id.value)
        )
        chapters = await self.db.execute(
            select(_chapters.c.id, _chapters.c.start_xpoint)
            .where(_chapters.c.book_id == book_id.value)
            .order_by(_chapters.c.chapter_number.nulls_last(), _chapters.c.id)
        )
        return BookXPoints(
            chapters_in_toc_order=[
                (ChapterId(row.id), _xpoint(row.start_xpoint)) for row in chapters
            ],
            highlights=await self._of_book(
                _highlights,
                book_id,
                HighlightId,
                lambda row: XPointRange.parse(row.start_xpoint, row.end_xpoint),
            ),
            sessions=await self._of_book(_sessions, book_id, ReadingSessionId, _xpoints),
            positions=await self._of_book(
                _positions, book_id, WebReadingPositionId, lambda row: _xpoint(row.xpoint)
            ),
            page_views={
                PageViewId(row.id): XPointRange.parse(row.start_xpoint, row.end_xpoint)
                for row in page_views
            },
        )

    async def save(self, book_id: BookId, offsets: BookOffsetsUpdate) -> None:
        await self._write_pairs(_chapters, offsets.chapters)
        await self._write_single(_positions, "offset", offsets.positions)
        await self._write_pairs(
            _highlights,
            {highlight_id: placed.offsets for highlight_id, placed in offsets.highlights.items()},
            chapter_id={
                highlight_id: placed.chapter_id.value if placed.chapter_id else None
                for highlight_id, placed in offsets.highlights.items()
            },
        )
        await self._write_pairs(_sessions, offsets.sessions)
        await self._write_pairs(_page_views, offsets.page_views)
        await self._delete(_highlights, offsets.unplaced_highlights)
        await self._delete(_page_views, offsets.unplaced_page_views)
        await self.db.execute(
            update(_books)
            .where(_books.c.id == book_id.value)
            .values(total_characters=offsets.length)
        )
        await self.db.commit()

    async def mark_counted_by(self, book_id: BookId, rule_version: int) -> None:
        await self.db.execute(
            update(_books).where(_books.c.id == book_id.value).values(offsets_version=rule_version)
        )
        await self.db.commit()

    async def _delete(self, rows_of: TableClause, ids: Sequence[EntityId]) -> None:
        """Delete the rows; the database cascades to what references them."""
        if ids:
            await self.db.execute(
                delete(rows_of).where(rows_of.c.id.in_([row.value for row in ids]))
            )

    async def _of_book[K: EntityId, V](
        self,
        rows_of: TableClause,
        book_id: BookId,
        key: Callable[[int], K],
        value: Callable[[Row[Any]], V],
    ) -> dict[K, V]:
        rows = await self.db.execute(select(*rows_of.c).where(rows_of.c.book_id == book_id.value))
        return {key(row.id): value(row) for row in rows}

    async def _write_single[K: EntityId](
        self,
        rows_of: TableClause,
        offset_column: str,
        offsets: Mapping[K, CharacterOffset | None],
    ) -> None:
        await self._write(
            rows_of,
            [{"row_id": key.value, "new": offset} for key, offset in offsets.items()],
            **{offset_column: _new_offset("new")},
        )

    async def _write_pairs[K: EntityId](
        self,
        rows_of: TableClause,
        offsets: Mapping[K, OffsetPair | None],
        **more_columns: Mapping[K, Any],
    ) -> None:
        """Write each row's offsets, and its value of every other column given."""
        await self._write(
            rows_of,
            [
                _pair_values(key, pair)
                | {f"new_{name}": values[key] for name, values in more_columns.items()}
                for key, pair in offsets.items()
            ],
            start_offset=_new_offset("new_start"),
            end_offset=_new_offset("new_end"),
            **{name: bindparam(f"new_{name}") for name in more_columns},
        )

    async def _write(
        self,
        rows_of: TableClause,
        values: list[dict[str, Any]],
        **columns: BindParameter[Any],
    ) -> None:
        if values:
            await self.db.execute(
                update(rows_of).where(rows_of.c.id == bindparam("row_id")).values(**columns),
                values,
            )
