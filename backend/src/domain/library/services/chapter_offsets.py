"""Where each chapter's own text lies in its book, in Character Offsets, and which
chapter a place in the book falls in."""

from collections.abc import Mapping, Sequence
from typing import overload

from src.domain.common.value_objects.character_offset import CharacterOffset, CharacterRange


@overload
def chapter_offsets(
    starts_in_toc_order: Sequence[CharacterOffset], total_characters: CharacterOffset
) -> Sequence[CharacterRange]: ...


@overload
def chapter_offsets(
    starts_in_toc_order: Sequence[CharacterOffset | None], total_characters: CharacterOffset
) -> Sequence[CharacterRange | None]: ...


def chapter_offsets(
    starts_in_toc_order: Sequence[CharacterOffset | None], total_characters: CharacterOffset
) -> Sequence[CharacterRange | None]:
    """Each chapter's own text, in the order given, ``None`` for a chapter without a start.

    A chapter's text runs to the next start in the book, the last one's to the book's
    end. Of chapters sharing a start, only the last in TOC order has text.
    """
    placed = sorted(
        (
            (start, toc_index)
            for toc_index, start in enumerate(starts_in_toc_order)
            if start is not None
        ),
        key=lambda placed_start: placed_start[0],
    )
    bounds = [start for start, _ in placed] + [total_characters]
    ranges: list[CharacterRange | None] = [None] * len(starts_in_toc_order)
    for (start, toc_index), end in zip(placed, bounds[1:], strict=True):
        ranges[toc_index] = CharacterRange(start, end)
    return ranges


def chapter_at[K](ranges: Mapping[K, CharacterRange | None], offset: CharacterOffset) -> K | None:
    """The key of the one range holding ``offset``, as chapter ranges do not overlap;
    ``None`` where no chapter has text, and a chapter without a range holds nothing."""
    return next(
        (
            key
            for key, chapter_range in ranges.items()
            if chapter_range is not None and chapter_range.contains(offset)
        ),
        None,
    )
