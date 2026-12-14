"""The text a set of Page Views read: 60 characters a second, 1,500 to a standard page."""

from datetime import timedelta

import pytest

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import CharacterOffset, CharacterRange
from src.domain.reading.services.read_text import PageViewSpan, ReadText, StandardPageRange


def characters(start: int, end: int) -> CharacterRange:
    return CharacterRange(CharacterOffset(start), CharacterOffset(end))


def shown(start: int, end: int, seconds: float) -> PageViewSpan:
    return PageViewSpan(characters(start, end), timedelta(seconds=seconds))


def test_a_page_shown_too_briefly_reads_nothing() -> None:
    read = ReadText.of([shown(0, 1500, 24)])

    assert read.ranges == ()
    assert read.pages == 0
    assert read.standard_page_ranges == ()


def test_a_page_shown_twice_counts_once() -> None:
    read = ReadText.of([shown(0, 1500, 25), shown(1500, 3000, 25), shown(0, 1500, 25)])

    assert read.characters == 3000
    assert read.pages == 2


def test_paging_back_and_forward_gives_one_range_and_a_jump_gives_a_second() -> None:
    read = ReadText.of(
        [
            shown(157_500, 159_000, 30),
            shown(156_000, 157_500, 30),
            shown(159_000, 160_500, 30),
            shown(210_000, 211_500, 30),
        ]
    )

    assert read.standard_page_ranges == (StandardPageRange(105, 107), StandardPageRange(141, 141))
    assert read.pages == 4


def test_a_range_ending_inside_a_page_reaches_that_page() -> None:
    read = ReadText.of([shown(1400, 1600, 10)])

    assert read.standard_page_ranges == (StandardPageRange(1, 2),)


def test_ranges_on_the_same_or_next_page_show_as_one_page_range() -> None:
    read = ReadText.of([shown(0, 600, 10), shown(900, 1200, 10), shown(1600, 2000, 10)])

    assert len(read.ranges) == 3
    assert read.standard_page_ranges == (StandardPageRange(1, 2),)


def test_less_than_half_a_page_rounds_to_no_pages() -> None:
    assert ReadText.of([shown(0, 700, 60)]).pages == 0
    assert ReadText.of([shown(0, 800, 60)]).pages == 1


def test_an_exact_half_page_always_rounds_up() -> None:
    assert ReadText.of([shown(0, 750, 60)]).pages == 1
    assert ReadText.of([shown(0, 2250, 60)]).pages == 2


def test_an_empty_page_view_reads_nothing() -> None:
    assert ReadText.of([shown(300, 300, 60)]).ranges == ()


@pytest.mark.parametrize(
    "ranges",
    [
        (characters(1500, 3000), characters(0, 1500)),
        (characters(0, 1500), characters(1500, 3000)),
        (characters(0, 1500), characters(1000, 3000)),
        (characters(300, 300),),
    ],
    ids=["out of order", "touching", "overlapping", "empty"],
)
def test_read_text_refuses_ranges_that_are_not_disjoint_and_ordered(
    ranges: tuple[CharacterRange, ...],
) -> None:
    with pytest.raises(DomainError):
        ReadText(ranges)
