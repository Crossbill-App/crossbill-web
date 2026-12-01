import pytest

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import CharacterOffset, CharacterRange


def chars(start: int, end: int) -> CharacterRange:
    return CharacterRange(CharacterOffset(start), CharacterOffset(end))


def test_an_offset_cannot_be_negative() -> None:
    with pytest.raises(ValueError, match="non-negative"):
        CharacterOffset(-1)


def test_offsets_order_by_their_count() -> None:
    assert sorted([CharacterOffset(12), CharacterOffset(3)]) == [
        CharacterOffset(3),
        CharacterOffset(12),
    ]


def test_a_range_cannot_end_before_it_starts() -> None:
    with pytest.raises(DomainError):
        chars(5, 4)


def test_a_range_counts_the_characters_between_its_ends() -> None:
    assert chars(3, 10).length == 7
    assert chars(4, 4).length == 0


def test_a_range_contains_its_start_but_not_its_end() -> None:
    span = chars(3, 6)

    assert [n for n in range(8) if span.contains(CharacterOffset(n))] == [3, 4, 5]


def test_the_overlap_counts_the_characters_both_ranges_share() -> None:
    span = chars(3, 6)

    assert span.overlap_length(chars(5, 9)) == 1
    assert span.overlap_length(chars(0, 10)) == 3
    assert chars(0, 10).overlap_length(span) == 3
    assert span.overlap_length(chars(6, 9)) == 0
    assert span.overlap_length(chars(8, 9)) == 0


def test_ranges_overlap_only_when_they_share_a_character() -> None:
    span = chars(3, 6)

    assert span.overlaps(chars(5, 9))
    assert span.overlaps(chars(0, 10))
    assert not span.overlaps(chars(6, 9))
    assert not span.overlaps(chars(0, 3))
    assert not span.overlaps(chars(4, 4))
