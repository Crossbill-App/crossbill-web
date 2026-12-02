"""Recompute every stored Character Offset of a book from its EPUB."""

import structlog

from src.application.library.protocols.book_offsets_service import (
    BookOffsets,
    BookOffsetsServiceProtocol,
)
from src.application.library.protocols.book_offsets_store import (
    BookOffsetsStoreProtocol,
    BookOffsetsUpdate,
    BookXPoints,
    PageViewId,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.placement import place_session
from src.domain.common.value_objects import BookId, CharacterRange
from src.domain.library.exceptions import EbookFileNotFoundError, UnreadableEpubError

logger = structlog.get_logger(__name__)


def _recomputed(offsets: BookOffsets, rows: BookXPoints) -> BookOffsetsUpdate:
    """The offsets the book's EPUB gives each row, and the Page Views it cannot place."""
    page_views: dict[PageViewId, CharacterRange] = {}
    unplaced: list[PageViewId] = []
    for page_view_id, xpoints in rows.page_views.items():
        placed = offsets.range_of(xpoints) if xpoints is not None else None
        if placed is None:
            unplaced.append(page_view_id)
        else:
            page_views[page_view_id] = placed
    return BookOffsetsUpdate(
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
        unplaced_page_views=unplaced,
    )


class RecomputeBookOffsetsUseCase:
    """Rewrite every stored Character Offset of a book from its EPUB, and record the rule.

    Offsets of different counting rules share the same columns, so each book records
    the rule that last recomputed all of its rows. Readers never look at it: an offset
    another rule counted differs from this rule's by little, and the app recomputes
    those books in the background soon after it starts. Each book commits on its own,
    so a run that stops part-way resumes where it left off.
    """

    def __init__(
        self,
        store: BookOffsetsStoreProtocol,
        file_repository: FileRepositoryProtocol,
        book_offsets_service: BookOffsetsServiceProtocol,
    ) -> None:
        self._store = store
        self._file_repository = file_repository
        self._book_offsets_service = book_offsets_service

    async def recompute_outdated(self) -> None:
        """Recompute every book whose offsets another rule, or no rule, last recomputed.

        A book whose EPUB is missing or unreadable is logged and left as it is, so the
        next run tries it again.
        """
        rule_version = self._book_offsets_service.rule_version
        for book in await self._store.books_not_counted_by(rule_version):
            try:
                epub = await read_stored_epub(
                    book, self._file_repository, self._book_offsets_service
                )
            except (EbookFileNotFoundError, UnreadableEpubError):
                logger.exception("book_offsets_not_recomputed", book_id=book.id.value)
                continue
            await self.recompute(book.id, epub.offsets)

    async def recompute(self, book_id: BookId, offsets: BookOffsets) -> None:
        """Recompute the book's offsets from its EPUB, already opened as ``offsets``."""
        update = _recomputed(offsets, await self._store.xpoints_of(book_id))
        await self._store.save(book_id, update, self._book_offsets_service.rule_version)
        logger.info(
            "book_offsets_recomputed",
            book_id=book_id.value,
            page_views_deleted=len(update.unplaced_page_views),
        )
