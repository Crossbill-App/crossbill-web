"""Chapter Coverage and Read Chapter, measured in characters of the book."""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from src.domain.common.value_objects.character_offset import CharacterRange
from src.domain.common.value_objects.ids import ChapterId
from src.domain.reading.services.read_text import PageViewSpan, ReadText

READ_CHAPTER_COVERAGE = 0.8


class ChapterReadState(StrEnum):
    READ = "read"
    NOT_READ = "not_read"
    UNMEASURABLE = "unmeasurable"


@dataclass(frozen=True)
class ChapterText:
    """The characters of a chapter's own text."""

    chapter_id: ChapterId
    offsets: CharacterRange


@dataclass(frozen=True)
class ChapterCoverage:
    """The share of a chapter's own text that was read, ``None`` when it has no text."""

    chapter_id: ChapterId
    coverage: float | None

    @property
    def read_state(self) -> ChapterReadState:
        if self.coverage is None:
            return ChapterReadState.UNMEASURABLE
        if self.coverage >= READ_CHAPTER_COVERAGE:
            return ChapterReadState.READ
        return ChapterReadState.NOT_READ


def measure_chapter_coverage(
    chapters_in_toc_order: Sequence[ChapterText], page_view_spans: Sequence[PageViewSpan]
) -> tuple[ChapterCoverage, ...]:
    """Measure every chapter's coverage from the Page Views of all its book's sessions."""
    read_ranges = ReadText.of(page_view_spans).ranges
    return tuple(
        ChapterCoverage(chapter.chapter_id, _coverage(chapter.offsets, read_ranges))
        for chapter in chapters_in_toc_order
    )


def _coverage(own_text: CharacterRange, read_ranges: Sequence[CharacterRange]) -> float | None:
    if own_text.length == 0:
        return None
    characters_read = sum(own_text.overlap_length(span) for span in read_ranges)
    return characters_read / own_text.length
