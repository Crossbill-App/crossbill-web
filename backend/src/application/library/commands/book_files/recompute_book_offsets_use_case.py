"""Recompute every stored Character Offset and Locator of a book from its EPUB."""

import asyncio
from collections.abc import Mapping, Sequence

import structlog

from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.book_offsets_store import (
    BookFile,
    BookOffsetsStoreProtocol,
    BookOffsetsUpdate,
    BookXPoints,
    PlacedHighlight,
)
from src.application.library.protocols.file_repository import (
    FileRepositoryProtocol,
    StoredEpubMissingError,
)
from src.application.library.stored_epub import read_stored_epub
from src.application.web_reader.commands.backfill_book_locators_use_case import (
    BackfillBookLocatorsUseCase,
)
from src.domain.common.value_objects import (
    ChapterId,
    CharacterOffset,
    CharacterRange,
    XPoint,
    XPointRange,
)
from src.domain.library.exceptions import UnreadableEpubError
from src.domain.library.services.chapter_offsets import chapter_at, chapter_offsets

logger = structlog.get_logger(__name__)


def _spans[K](
    book_locations: BookLocations, rows: Mapping[K, XPointRange]
) -> tuple[dict[K, CharacterRange], list[K]]:
    """The characters each row's xpoints span, and the rows the book cannot place."""
    placed: dict[K, CharacterRange] = {}
    unplaced: list[K] = []
    for key, xpoints in rows.items():
        span = book_locations.range_of(xpoints)
        if span is None:
            unplaced.append(key)
        else:
            placed[key] = span
    return placed, unplaced


def _offset(book_locations: BookLocations, xpoint: XPoint | None) -> CharacterOffset | None:
    return book_locations.offset_of(xpoint) if xpoint is not None else None


def _points[K](book_locations: BookLocations, rows: Mapping[K, XPoint]) -> dict[K, CharacterOffset]:
    """The offset of each row's xpoint; a row the book cannot place is left out."""
    return {
        key: offset
        for key, xpoint in rows.items()
        if (offset := book_locations.offset_of(xpoint)) is not None
    }


def _chapter_ranges(
    book_locations: BookLocations, chapters_in_toc_order: Sequence[tuple[ChapterId, XPoint | None]]
) -> dict[ChapterId, CharacterRange]:
    """The text of each chapter the book can place; one it cannot place is left out."""
    ranges = chapter_offsets(
        [_offset(book_locations, xpoint) for _, xpoint in chapters_in_toc_order],
        book_locations.length,
    )
    return {
        chapter_id: chapter_range
        for (chapter_id, _), chapter_range in zip(chapters_in_toc_order, ranges, strict=True)
        if chapter_range is not None
    }


def _recomputed(book_locations: BookLocations, rows: BookXPoints) -> BookOffsetsUpdate:
    """The offsets the book's EPUB gives each row, the chapter those give each
    highlight, and the rows it cannot place."""
    chapters = _chapter_ranges(book_locations, rows.chapters_in_toc_order)
    highlights, unplaced_highlights = _spans(book_locations, rows.highlights)
    page_views, unplaced_page_views = _spans(book_locations, rows.page_views)
    return BookOffsetsUpdate(
        length=book_locations.length,
        chapters=chapters,
        highlights={
            highlight_id: PlacedHighlight(span, chapter_at(chapters, span.start))
            for highlight_id, span in highlights.items()
        },
        sessions=_points(book_locations, rows.sessions),
        positions=_points(book_locations, rows.positions),
        page_views=page_views,
        unplaced_highlights=unplaced_highlights,
        unplaced_page_views=unplaced_page_views,
    )


class RecomputeBookOffsetsUseCase:
    """Rewrite every stored Character Offset and Locator of a book from its EPUB, and
    record the rule.

    Offsets of different counting rules share the same columns, so each book records
    the rule that last recomputed all of its rows. Readers never look at it: an offset
    another rule counted differs from this rule's by little, and the app recomputes
    those books in the background soon after it starts. A derived Locator's
    ``progression`` counts characters by the same rule, so the book's Locators are
    derived again in the same run, and the rule is recorded only once both are stored.
    Each book commits on its own, so a run that stops part-way resumes where it left
    off.
    """

    def __init__(
        self,
        store: BookOffsetsStoreProtocol,
        file_repository: FileRepositoryProtocol,
        book_locations_service: BookLocationsServiceProtocol,
        backfill_book_locators_use_case: BackfillBookLocatorsUseCase,
    ) -> None:
        self._store = store
        self._file_repository = file_repository
        self._book_locations_service = book_locations_service
        self._backfill_book_locators_use_case = backfill_book_locators_use_case

    async def recompute_outdated(self) -> None:
        """Recompute every book whose offsets another rule, or no rule, last recomputed.

        A book whose EPUB is lost from storage or unreadable is logged and left as it
        is, so the next run tries it again.
        """
        rule_version = self._book_locations_service.rule_version
        for book in await self._store.books_not_counted_by(rule_version):
            try:
                book_locations = await read_stored_epub(
                    book, self._file_repository, self._book_locations_service
                )
            except (StoredEpubMissingError, UnreadableEpubError):
                logger.exception("book_offsets_not_recomputed", book_id=book.id.value)
                continue
            await self.recompute(book, book_locations)

    async def recompute(self, book: BookFile, book_locations: BookLocations) -> None:
        """Recompute the book's offsets and Locators from its EPUB, already opened as
        ``book_locations``.

        A highlight or Page View whose xpoints name no place in the EPUB is deleted:
        every one of them has offsets, and xpoints the book cannot place are wrong for
        it. Deleting a highlight takes what hangs off it with it, its flashcards
        included, so each one is logged by its xpoints.

        A chapter, reading session or web reading position whose xpoint names no place in
        the EPUB is a fault, since each is only ever placed in that EPUB: it is logged and
        keeps the offsets it has.

        The rule is recorded only once the Locators are stored too; a book whose
        Locators fail to store keeps its new offsets and is recomputed by the next run.
        """
        book_id = book.id
        rows = await self._store.xpoints_of(book_id)
        # Off the event loop, which an embedded worker shares with the app: placing
        # every row of a book resolves each of its xpoints against the EPUB.
        update = await asyncio.to_thread(_recomputed, book_locations, rows)
        for chapter_id, xpoint in rows.chapters_in_toc_order:
            if chapter_id not in update.chapters:
                logger.error(
                    "chapter_not_placed",
                    book_id=book_id.value,
                    chapter_id=chapter_id.value,
                    start_xpoint=xpoint.to_string() if xpoint is not None else None,
                )
        for session_id, xpoint in rows.sessions.items():
            if session_id not in update.sessions:
                logger.error(
                    "session_not_placed",
                    book_id=book_id.value,
                    session_id=session_id.value,
                    xpoint=xpoint.to_string(),
                )
        for position_id, xpoint in rows.positions.items():
            if position_id not in update.positions:
                logger.error(
                    "position_not_placed",
                    book_id=book_id.value,
                    position_id=position_id.value,
                    xpoint=xpoint.to_string(),
                )
        for highlight_id in update.unplaced_highlights:
            xpoints = rows.highlights[highlight_id]
            logger.warning(
                "deleting_unplaceable_highlight",
                book_id=book_id.value,
                highlight_id=highlight_id.value,
                start_xpoint=xpoints.start.to_string(),
                end_xpoint=xpoints.end.to_string(),
            )
        await self._store.save(book_id, update)
        # After the offsets, so the highlights deleted above get no Locator. Unlike the
        # offsets it reads whole rows, so one this book cannot map must not stop the run.
        try:
            stored = await self._backfill_book_locators_use_case.backfill_book_locators(
                book_id, book.user_id, book_locations
            )
        except Exception:
            logger.exception("book_locators_not_rederived", book_id=book_id.value)
            stored = False
        if not stored:
            # Left unmarked, so the next run tries the book again.
            return
        await self._store.mark_counted_by(book_id, self._book_locations_service.rule_version)
        logger.info(
            "book_offsets_recomputed",
            book_id=book_id.value,
            highlights_deleted=len(update.unplaced_highlights),
            page_views_deleted=len(update.unplaced_page_views),
        )
