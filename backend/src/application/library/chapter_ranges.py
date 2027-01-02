"""Each stored chapter's own text, placed in the book's EPUB anew by its xpoint."""

from collections.abc import Sequence

from src.application.library.protocols.book_opener import OpenedBook
from src.domain.common.value_objects import ChapterId, CharacterRange, XPoint
from src.domain.library.services.chapter_offsets import chapter_offsets


def chapter_ranges(
    opened_book: OpenedBook, chapters_in_toc_order: Sequence[tuple[ChapterId, XPoint | None]]
) -> dict[ChapterId, CharacterRange]:
    """The text of each chapter the book can place; one it cannot place is left out."""
    ranges = chapter_offsets(
        [
            opened_book.offset_of(xpoint) if xpoint is not None else None
            for _, xpoint in chapters_in_toc_order
        ],
        opened_book.total_characters,
    )
    return {
        chapter_id: chapter_range
        for (chapter_id, _), chapter_range in zip(chapters_in_toc_order, ranges, strict=True)
        if chapter_range is not None
    }
