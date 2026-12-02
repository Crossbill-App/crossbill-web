"""Recompute every stored Character Offset of a book from its EPUB."""

from collections.abc import Mapping, Sequence

import structlog

from src.application.library.protocols.book_offsets_service import (
    BookOffsets,
    BookOffsetsServiceProtocol,
)
from src.application.library.protocols.book_offsets_store import (
    BookOffsetsStoreProtocol,
    BookOffsetsUpdate,
    BookXPoints,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.placement import place_session
from src.domain.common.value_objects import (
    BookId,
    ChapterId,
    CharacterRange,
    XPoint,
    XPointRange,
)
from src.domain.library.exceptions import EbookFileNotFoundError, UnreadableEpubError
from src.domain.library.services.chapter_offsets import chapter_offsets

logger = structlog.get_logger(__name__)


def _spans[K](
    offsets: BookOffsets, rows: Mapping[K, XPointRange]
) -> tuple[dict[K, CharacterRange], list[K]]:
    """The characters each row's xpoints span, and the rows the book cannot place."""
    placed: dict[K, CharacterRange] = {}
    unplaced: list[K] = []
    for key, xpoints in rows.items():
        span = offsets.range_of(xpoints)
        if span is None:
            unplaced.append(key)
        else:
            placed[key] = span
    return placed, unplaced


def _chapter_ranges(
    offsets: BookOffsets, chapters_in_toc_order: Sequence[tuple[ChapterId, XPoint | None]]
) -> dict[ChapterId, CharacterRange | None]:
    ranges = chapter_offsets(
        [
            offsets.offset_of(xpoint) if xpoint is not None else None
            for _, xpoint in chapters_in_toc_order
        ],
        offsets.length,
    )
    return {
        chapter_id: chapter_range
        for (chapter_id, _), chapter_range in zip(chapters_in_toc_order, ranges, strict=True)
    }


def _recomputed(offsets: BookOffsets, rows: BookXPoints) -> BookOffsetsUpdate:
    """The offsets the book's EPUB gives each row, and the rows it cannot place."""
    highlights, unplaced_highlights = _spans(offsets, rows.highlights)
    page_views, unplaced_page_views = _spans(offsets, rows.page_views)
    return BookOffsetsUpdate(
        length=offsets.length,
        chapters=_chapter_ranges(offsets, rows.chapters_in_toc_order),
        highlights=highlights,
        sessions={
            session_id: place_session(offsets, xpoints) if xpoints is not None else None
            for session_id, xpoints in rows.sessions.items()
        },
        positions={
            position_id: offsets.offset_of(xpoint) if xpoint is not None else None
            for position_id, xpoint in rows.positions.items()
        },
        page_views=page_views,
        unplaced_highlights=unplaced_highlights,
        unplaced_page_views=unplaced_page_views,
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
        """Recompute the book's offsets from its EPUB, already opened as ``offsets``.

        A highlight or Page View whose xpoints name no place in the EPUB is deleted:
        every one of them has offsets, and xpoints the book cannot place are wrong for
        it. Deleting a highlight takes what hangs off it with it, its flashcards
        included, so each one is logged by its xpoints.
        """
        rows = await self._store.xpoints_of(book_id)
        update = _recomputed(offsets, rows)
        for highlight_id in update.unplaced_highlights:
            xpoints = rows.highlights[highlight_id]
            logger.warning(
                "deleting_unplaceable_highlight",
                book_id=book_id.value,
                highlight_id=highlight_id.value,
                start_xpoint=xpoints.start.to_string(),
                end_xpoint=xpoints.end.to_string(),
            )
        await self._store.save(book_id, update, self._book_offsets_service.rule_version)
        logger.info(
            "book_offsets_recomputed",
            book_id=book_id.value,
            highlights_deleted=len(update.unplaced_highlights),
            page_views_deleted=len(update.unplaced_page_views),
        )
