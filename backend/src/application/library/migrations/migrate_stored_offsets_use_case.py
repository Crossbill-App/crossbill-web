"""Recompute every stored Character Offset of every user's books."""

from collections.abc import Iterable
from dataclasses import dataclass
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
class RowCount:
    placed: int = 0
    left_null: int = 0

    @classmethod
    def of(cls, offsets: Iterable[object | None]) -> Self:
        values = list(offsets)
        placed = sum(value is not None for value in values)
        return cls(placed=placed, left_null=len(values) - placed)

    def __add__(self, other: Self) -> Self:
        return type(self)(self.placed + other.placed, self.left_null + other.left_null)


@dataclass(frozen=True)
class StoredOffsetsReport:
    books: int = 0
    chapters: RowCount = RowCount()
    highlights: RowCount = RowCount()
    sessions: RowCount = RowCount()
    positions: RowCount = RowCount()
    page_views_placed: int = 0
    page_views_deleted: int = 0

    @classmethod
    def of_book(cls, update: BookOffsetsUpdate, deleted: list[PageViewId]) -> Self:
        return cls(
            books=1,
            chapters=RowCount.of(update.chapters.values()),
            highlights=RowCount.of(update.highlights.values()),
            sessions=RowCount.of(update.sessions.values()),
            positions=RowCount.of(update.positions.values()),
            page_views_placed=len(update.page_views),
            page_views_deleted=len(deleted),
        )

    def __add__(self, other: Self) -> Self:
        return type(self)(
            books=self.books + other.books,
            chapters=self.chapters + other.chapters,
            highlights=self.highlights + other.highlights,
            sessions=self.sessions + other.sessions,
            positions=self.positions + other.positions,
            page_views_placed=self.page_views_placed + other.page_views_placed,
            page_views_deleted=self.page_views_deleted + other.page_views_deleted,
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

    This exists for data migrations only: the one that introduced offsets counted by
    crossbill-location, and one for every later major version of that library, since
    a major version can move offsets. It overwrites every offset whatever it held, and
    deletes the Page Views their book can no longer place. It must not be wired into
    the DI container or reached from any router or worker task.

    A book without a readable EPUB raises, so no offset is ever left from a rule other
    than the current one. Nothing is committed here: the caller owns the transaction.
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
