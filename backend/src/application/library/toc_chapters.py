"""The chapters a book's table of contents states, each with its place in the text."""

from collections.abc import Sequence
from dataclasses import dataclass

from src.application.library.parsed_epub import TocEntry
from src.application.library.protocols.book_locations_service import BookLocations
from src.domain.common.value_objects import Caret, CharacterOffset
from src.domain.library.entities.chapter import TocChapter
from src.domain.library.services.chapter_offsets import chapter_offsets


@dataclass(frozen=True)
class _TargetedEntry:
    """An entry that is a chapter, with the chapters under it."""

    title: str
    target: Caret
    children: tuple["_TargetedEntry", ...]


def chapters_from_toc(toc: Sequence[TocEntry], locations: BookLocations) -> list[TocChapter]:
    """One chapter per entry that has a title and a target, in reading order, numbered
    from 1.

    An entry that links somewhere has that place as its target. An entry that links
    nowhere takes the target of the first chapter under it. An entry without a title,
    one whose link has no target in the book and one that links nowhere with no
    chapter under it are no chapters, and the chapters under them hang off the
    chapter above.

    A chapter's end xpoint names the place its text ends at: the start xpoint of the
    first chapter in reading order that starts there. A chapter whose text runs to the
    end of the book has none.
    """
    chapters = _flatten(_with_targets(toc, locations), None, [])
    ranges = chapter_offsets(
        [entry.target.offset for entry, _ in chapters], locations.total_characters
    )
    xpoint_at: dict[CharacterOffset, str] = {}
    for entry, _ in chapters:
        xpoint_at.setdefault(entry.target.offset, entry.target.xpoint.to_string())
    return [
        TocChapter(
            name=entry.title,
            chapter_number=index + 1,
            start_xpoint=entry.target.xpoint.to_string(),
            end_xpoint=xpoint_at.get(offsets.end),
            parent_index=parent,
            offsets=offsets,
        )
        for index, ((entry, parent), offsets) in enumerate(zip(chapters, ranges, strict=True))
    ]


def _with_targets(toc: Sequence[TocEntry], locations: BookLocations) -> tuple[_TargetedEntry, ...]:
    """The chapters of one level: each entry that is one, or else the chapters under it."""
    level: list[_TargetedEntry] = []
    for entry in toc:
        children = _with_targets(entry.children, locations)
        if entry.href:
            target = locations.target_of(entry.href)
        else:
            target = children[0].target if children else None
        if target is not None and entry.title.strip():
            level.append(_TargetedEntry(entry.title, target, children))
        else:
            level.extend(children)
    return tuple(level)


def _flatten(
    level: Sequence[_TargetedEntry],
    parent: int | None,
    chapters: list[tuple[_TargetedEntry, int | None]],
) -> list[tuple[_TargetedEntry, int | None]]:
    """Each chapter with the position of the chapter it hangs off, depth first."""
    for entry in level:
        index = len(chapters)
        chapters.append((entry, parent))
        _flatten(entry.children, index, chapters)
    return chapters
