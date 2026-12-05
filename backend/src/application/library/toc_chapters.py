"""The chapters a book's table of contents states, each with its place in the text."""

from collections.abc import Sequence
from dataclasses import dataclass

from src.application.library.locations import LinkTarget
from src.application.library.protocols.book_locations_service import BookLocations
from src.application.web_reader.publications import TocEntry
from src.domain.common.value_objects import CharacterOffset
from src.domain.library.entities.chapter import TocChapter
from src.domain.library.services.chapter_offsets import chapter_offsets


@dataclass(frozen=True)
class _PlacedEntry:
    """An entry that is a chapter, with the chapters under it."""

    title: str
    target: LinkTarget
    children: tuple["_PlacedEntry", ...]


def chapters_from_toc(toc: Sequence[TocEntry], locations: BookLocations) -> list[TocChapter]:
    """One chapter per entry that has a title and a place, in reading order, numbered
    from 1.

    An entry that links somewhere is placed there. A heading that links nowhere takes
    the place of the first chapter under it. An entry without a title, one whose link
    the book cannot place and a heading with no chapter under it are no chapters, and
    the chapters under them hang off the chapter above.

    A chapter's end xpoint names the place its text ends at: the start xpoint of the
    first chapter in reading order that starts there. A chapter whose text runs to the
    end of the book has none.
    """
    chapters = _flatten(_placed(toc, locations), None, [])
    ranges = chapter_offsets([entry.target.offset for entry, _ in chapters], locations.length)
    xpoint_at: dict[CharacterOffset, str] = {}
    for entry, _ in chapters:
        xpoint_at.setdefault(entry.target.offset, entry.target.xpoint.to_string())
    return [
        TocChapter(
            name=entry.title,
            chapter_number=index + 1,
            parent_name=chapters[parent][0].title if parent is not None else None,
            start_xpoint=entry.target.xpoint.to_string(),
            end_xpoint=xpoint_at.get(offsets.end) if offsets else None,
            parent_index=parent,
            offsets=offsets,
        )
        for index, ((entry, parent), offsets) in enumerate(zip(chapters, ranges, strict=True))
    ]


def _placed(toc: Sequence[TocEntry], locations: BookLocations) -> tuple[_PlacedEntry, ...]:
    """The chapters of one level: each entry that is one, or else the chapters under it."""
    level: list[_PlacedEntry] = []
    for entry in toc:
        children = _placed(entry.children, locations)
        if entry.href:
            target = locations.target_of(entry.href)
        else:
            target = children[0].target if children else None
        if target is not None and entry.title.strip():
            level.append(_PlacedEntry(entry.title, target, children))
        else:
            level.extend(children)
    return tuple(level)


def _flatten(
    level: Sequence[_PlacedEntry],
    parent: int | None,
    chapters: list[tuple[_PlacedEntry, int | None]],
) -> list[tuple[_PlacedEntry, int | None]]:
    """Each chapter with the position of the chapter it hangs off, depth first."""
    for entry in level:
        index = len(chapters)
        chapters.append((entry, parent))
        _flatten(entry.children, index, chapters)
    return chapters
