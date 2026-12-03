"""Each chapter's own text, from where it starts in the book to the next start."""

from src.domain.common.value_objects import CharacterOffset, CharacterRange
from src.domain.library.services.chapter_offsets import chapter_at, chapter_offsets

LENGTH = CharacterOffset(1500)


def starts(*offsets: int | None) -> list[CharacterOffset | None]:
    return [CharacterOffset(offset) if offset is not None else None for offset in offsets]


def text(start: int, end: int) -> CharacterRange:
    return CharacterRange(CharacterOffset(start), CharacterOffset(end))


def test_a_chapter_runs_to_the_next_start_and_the_last_to_the_end_of_the_book() -> None:
    assert chapter_offsets(starts(0, 500, 1000), LENGTH) == [
        text(0, 500),
        text(500, 1000),
        text(1000, 1500),
    ]


def test_a_chapter_listed_out_of_book_order_runs_to_the_next_start_in_the_book() -> None:
    assert chapter_offsets(starts(0, 1000, 500), LENGTH) == [
        text(0, 500),
        text(1000, 1500),
        text(500, 1000),
    ]


def test_a_parent_owns_only_its_text_before_its_first_child() -> None:
    assert chapter_offsets(starts(0, 100), LENGTH) == [text(0, 100), text(100, 1500)]


def test_of_chapters_sharing_a_start_only_the_last_in_toc_order_has_text() -> None:
    assert chapter_offsets(starts(0, 0, 600, 600), LENGTH) == [
        text(0, 0),
        text(0, 600),
        text(600, 600),
        text(600, 1500),
    ]


def test_a_chapter_without_a_start_has_no_text_and_does_not_end_the_one_before() -> None:
    assert chapter_offsets(starts(0, None, 600), LENGTH) == [text(0, 600), None, text(600, 1500)]


def test_a_book_without_chapters_has_no_ranges() -> None:
    assert chapter_offsets([], LENGTH) == []


CHAPTERS = {"one": text(100, 500), "unplaced": None, "two": text(500, 1500)}


def test_a_chapter_holds_its_first_character() -> None:
    assert chapter_at(CHAPTERS, CharacterOffset(100)) == "one"


def test_the_character_a_chapter_ends_at_is_the_next_chapters() -> None:
    assert chapter_at(CHAPTERS, CharacterOffset(500)) == "two"


def test_no_chapter_holds_the_text_before_the_first() -> None:
    assert chapter_at(CHAPTERS, CharacterOffset(99)) is None


def test_a_chapter_without_a_range_holds_nothing() -> None:
    assert chapter_at({"unplaced": None}, CharacterOffset(0)) is None
