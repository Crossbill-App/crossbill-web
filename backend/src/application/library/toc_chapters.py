"""The chapters a book's table of contents states, each with its place in the text."""

from collections.abc import Sequence

from src.application.library.locations import LinkTarget
from src.application.library.protocols.book_locations_service import BookLocations
from src.application.web_reader.publications import TocEntry
from src.domain.library.entities.chapter import TocChapter
from src.domain.library.services.chapter_offsets import chapter_offsets


def chapters_from_toc(toc: Sequence[TocEntry], locations: BookLocations) -> list[TocChapter]:
    """One chapter per titled entry, in reading order, numbered from 1.

    An entry without a title is no chapter, and the entries under it hang off the
    chapter above it. A chapter whose entry links nowhere the book can place has no
    xpoint and no text. A chapter ends at the xpoint the next placed chapter starts at;
    the last one has no end xpoint.
    """
    entries = _flatten(toc, None, [])
    targets = [locations.target_of(entry.href) if entry.href else None for entry, _ in entries]
    ranges = chapter_offsets(
        [target.offset if target else None for target in targets], locations.length
    )
    return [
        TocChapter(
            name=entry.title,
            chapter_number=index + 1,
            parent_name=entries[parent][0].title if parent is not None else None,
            start_xpoint=target.xpoint.to_string() if target else None,
            end_xpoint=_next_start(targets[index + 1 :]),
            parent_index=parent,
            offsets=offsets,
        )
        for index, ((entry, parent), target, offsets) in enumerate(
            zip(entries, targets, ranges, strict=True)
        )
    ]


def _flatten(
    toc: Sequence[TocEntry], parent: int | None, entries: list[tuple[TocEntry, int | None]]
) -> list[tuple[TocEntry, int | None]]:
    """Each titled entry with the position of the entry it hangs off, depth first."""
    for entry in toc:
        above = parent
        if entry.title.strip():
            above = len(entries)
            entries.append((entry, parent))
        _flatten(entry.children, above, entries)
    return entries


def _next_start(later: Sequence[LinkTarget | None]) -> str | None:
    return next((target.xpoint.to_string() for target in later if target), None)
