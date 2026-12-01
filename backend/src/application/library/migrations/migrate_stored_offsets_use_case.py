"""Recompute every stored Character Offset of every user's books."""

from collections.abc import Iterable
from dataclasses import dataclass, fields, replace
from typing import Self

import structlog

from src.application.library.migrations.stored_offsets_store import (
    BookOffsetsUpdate,
    BookXPoints,
    PageViewId,
    StoredOffsetsStoreProtocol,
)
from src.application.library.protocols.book_offsets_service import (
    BookOffsets,
    BookOffsetsServiceProtocol,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.placement import place_session
from src.domain.common.value_objects import CharacterRange

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class _Tally:
    """Counts that add up field by field."""

    def __add__(self, other: Self) -> Self:
        return replace(
            self,
            **{
                count.name: getattr(self, count.name) + getattr(other, count.name)
                for count in fields(self)
            },
        )


@dataclass(frozen=True)
class RowCount(_Tally):
    placed: int = 0
    left_null: int = 0

    @classmethod
    def of(cls, offsets: Iterable[object | None]) -> Self:
        values = list(offsets)
        placed = sum(value is not None for value in values)
        return cls(placed=placed, left_null=len(values) - placed)


@dataclass(frozen=True)
class StoredOffsetsReport(_Tally):
    """Each ``RowCount`` counts the ``BookOffsetsUpdate`` field of the same name."""

    books: int = 0
    chapters: RowCount = RowCount()
    highlights: RowCount = RowCount()
    sessions: RowCount = RowCount()
    positions: RowCount = RowCount()
    page_views_placed: int = 0
    page_views_deleted: int = 0

    @classmethod
    def of_book(cls, update: BookOffsetsUpdate, deleted: list[PageViewId]) -> Self:
        book = cls(
            books=1, page_views_placed=len(update.page_views), page_views_deleted=len(deleted)
        )
        return replace(
            book,
            **{
                row_kind.name: RowCount.of(getattr(update, row_kind.name).values())
                for row_kind in fields(cls)
                if isinstance(row_kind.default, RowCount)
            },
        )


def _recomputed(
    offsets: BookOffsets, rows: BookXPoints
) -> tuple[BookOffsetsUpdate, list[PageViewId]]:
    """The offsets the book's EPUB gives each row, and the Page Views it cannot place."""
    page_views: dict[PageViewId, CharacterRange] = {}
    unplaced: list[PageViewId] = []
    for page_view_id, xpoints in rows.page_views.items():
        placed = offsets.range_of(xpoints) if xpoints is not None else None
        if placed is None:
            unplaced.append(page_view_id)
        else:
            page_views[page_view_id] = placed
    update = BookOffsetsUpdate(
        length=offsets.length,
        chapters={
            chapter_id: offsets.offset_of(xpoint) if xpoint is not None else None
            for chapter_id, xpoint in rows.chapters.items()
        },
        highlights={
            highlight_id: offsets.range_of(xpoints) if xpoints is not None else None
            for highlight_id, xpoints in rows.highlights.items()
        },
        sessions={
            session_id: place_session(offsets, xpoints) if xpoints is not None else None
            for session_id, xpoints in rows.sessions.items()
        },
        positions={
            position_id: offsets.offset_of(xpoint) if xpoint is not None else None
            for position_id, xpoint in rows.positions.items()
        },
        page_views=page_views,
    )
    return update, unplaced


class MigrateStoredOffsetsUseCase:
    """Rewrite every stored Character Offset of every user's books from their EPUBs.

    This exists for data migrations only: one for every major version of
    crossbill-location, since a major version can move offsets. It overwrites every
    offset whatever it held, and deletes the Page Views their book can no longer place.
    It must not be wired into the DI container or reached from any router or worker task.

    All or nothing: the offsets of two rules share the same columns and nothing records
    which rule wrote a row, so a book without a readable EPUB raises rather than leave
    its rows to the old rule. Nothing is committed here: the caller owns the transaction,
    and commits only once every book succeeded.
    """

    def __init__(
        self,
        store: StoredOffsetsStoreProtocol,
        file_repository: FileRepositoryProtocol,
        book_offsets_service: BookOffsetsServiceProtocol,
    ) -> None:
        self._store = store
        self._file_repository = file_repository
        self._book_offsets_service = book_offsets_service

    async def migrate_all(self) -> StoredOffsetsReport:
        """Recompute the offsets of every book, one book at a time.

        Raises:
            EbookFileNotFoundError: If a book has no stored EPUB.
            UnreadableEpubError: If a book's EPUB cannot be read; its id is logged first.
        """
        report = StoredOffsetsReport()
        for book in await self._store.list_books():
            logger.info("recomputing_stored_offsets", book_id=book.id.value)
            epub = await read_stored_epub(book, self._file_repository, self._book_offsets_service)
            update, unplaced = _recomputed(epub.offsets, await self._store.xpoints_of(book.id))
            await self._store.write_offsets(book.id, update)
            await self._store.delete_page_views(unplaced)
            report += StoredOffsetsReport.of_book(update, unplaced)
        return report
