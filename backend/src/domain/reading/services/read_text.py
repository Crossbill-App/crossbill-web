"""What a set of Page Views add up to: the text they stayed on screen long enough to read,
counted in characters, and the time they were on screen."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import timedelta
from itertools import pairwise
from typing import Self

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects.character_offset import CharacterRange

READING_SPEED_CHARACTERS_PER_SECOND = 60
STANDARD_PAGE_CHARACTERS = 1500


@dataclass(frozen=True)
class PageViewSpan:
    """The slice of a Page View that reading needs: its characters and time on screen."""

    characters: CharacterRange
    duration: timedelta

    @property
    def stayed_long_enough_to_read(self) -> bool:
        seconds_needed = self.characters.length / READING_SPEED_CHARACTERS_PER_SECOND
        return self.duration.total_seconds() >= seconds_needed


@dataclass(frozen=True)
class StandardPageRange:
    """Standard pages ``first`` to ``last``, both included, numbered from 1."""

    first: int
    last: int


def standard_pages(characters: int) -> int:
    """Characters as a whole number of standard pages, an exact half rounding up."""
    return (characters + STANDARD_PAGE_CHARACTERS // 2) // STANDARD_PAGE_CHARACTERS


@dataclass(frozen=True)
class ReadText:
    """Disjoint, non-empty character ranges in book order."""

    ranges: tuple[CharacterRange, ...]

    def __post_init__(self) -> None:
        if any(read_range.length == 0 for read_range in self.ranges):
            raise DomainError("Read text cannot hold an empty range")
        if any(later.start <= earlier.end for earlier, later in pairwise(self.ranges)):
            raise DomainError("Read text ranges must be disjoint and in book order")

    @classmethod
    def of(cls, page_view_spans: Iterable[PageViewSpan]) -> Self:
        merged: list[CharacterRange] = []
        read = (
            page_view_span.characters
            for page_view_span in page_view_spans
            if page_view_span.stayed_long_enough_to_read
        )
        for current in sorted(read, key=lambda r: r.start):
            if current.length == 0:
                continue
            if merged and current.start <= merged[-1].end:
                merged[-1] = CharacterRange(merged[-1].start, max(merged[-1].end, current.end))
            else:
                merged.append(current)
        return cls(tuple(merged))

    @property
    def characters(self) -> int:
        return sum(read_range.length for read_range in self.ranges)

    @property
    def pages(self) -> int:
        return standard_pages(self.characters)

    @property
    def standard_page_ranges(self) -> tuple[StandardPageRange, ...]:
        """The pages the ranges touch; ranges whose pages meet or overlap are joined."""
        joined: list[StandardPageRange] = []
        for read_range in self.ranges:
            first = read_range.start.value // STANDARD_PAGE_CHARACTERS + 1
            last = (read_range.end.value - 1) // STANDARD_PAGE_CHARACTERS + 1
            if joined and first <= joined[-1].last + 1:
                joined[-1] = StandardPageRange(joined[-1].first, last)
            else:
                joined.append(StandardPageRange(first, last))
        return tuple(joined)


@dataclass(frozen=True)
class PageViewTotals:
    """What a Reading Session's Page Views add up to: its read text and its Reading Time."""

    read_text: ReadText
    reading_time: timedelta

    @classmethod
    def of(cls, page_view_spans: Iterable[PageViewSpan]) -> Self:
        page_view_spans = tuple(page_view_spans)
        return cls(
            read_text=ReadText.of(page_view_spans),
            reading_time=sum(
                (page_view_span.duration for page_view_span in page_view_spans), timedelta()
            ),
        )
