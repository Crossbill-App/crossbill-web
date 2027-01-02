"""Chunks of hand-built books, each of whose files is given as its paragraphs."""

from collections.abc import Mapping, Sequence
from itertools import pairwise

import pytest

from src.application.library.protocols.book_opener import OpenedBook
from src.application.semantic.chunking import Chunk, chunks_of
from src.domain.common.value_objects import ChapterId, CharacterOffset, CharacterRange
from src.infrastructure.library.services.crossbill_location_book_opener import (
    CrossbillLocationBookOpener,
)
from tests.epub_builders import build_epub, epub_of_bodies

# A Chunk aims at 820 characters.
SENTENCE = "Every one of these sentences has the same few words. "  # 53 characters


def opened(*files: str) -> OpenedBook:
    return CrossbillLocationBookOpener().open(epub_of_bodies(*files))


def paragraphs(*texts: str) -> str:
    return "".join(f"<p>{text}</p>" for text in texts)


def chapters(*spans: tuple[int, int]) -> Mapping[ChapterId, CharacterRange]:
    return {
        ChapterId(number): CharacterRange(CharacterOffset(start), CharacterOffset(end))
        for number, (start, end) in enumerate(spans, start=1)
    }


def offsets(chunks: Sequence[Chunk]) -> list[tuple[int, int]]:
    return [
        (chunk.placement.offsets.start.value, chunk.placement.offsets.end.value) for chunk in chunks
    ]


def test_whole_paragraphs_are_merged_to_about_the_target() -> None:
    book = opened(paragraphs("a" * 400, "b" * 400, "c" * 400, "d" * 400, "e" * 400))

    chunks = chunks_of(book, {})

    assert offsets(chunks) == [(0, 800), (800, 1600), (1600, 2000)]
    assert chunks[0].text == "a" * 400 + "\n" + "b" * 400


def test_a_chunk_ends_where_its_length_is_nearest_the_target() -> None:
    over = opened(paragraphs("a" * 600, "b" * 400, "c" * 600))
    under = opened(paragraphs("a" * 600, "b" * 500, "c" * 600))

    assert offsets(chunks_of(over, {})) == [(0, 1000), (1000, 1600)]
    assert offsets(chunks_of(under, {})) == [(0, 600), (600, 1700)]


def test_no_chunk_crosses_a_chapter_and_text_before_the_first_has_none() -> None:
    book = opened(paragraphs("a" * 100, "b" * 100, "c" * 100))

    chunks = chunks_of(book, chapters((100, 200), (200, 300)))

    assert offsets(chunks) == [(0, 100), (100, 200), (200, 300)]
    assert [chunk.chapter_id for chunk in chunks] == [None, ChapterId(1), ChapterId(2)]


def test_a_chapter_without_text_of_its_own_has_no_chunk() -> None:
    book = opened(paragraphs("a" * 100))

    chunks = chunks_of(book, chapters((0, 0), (0, 100)))

    assert [chunk.chapter_id for chunk in chunks] == [ChapterId(2)]


def test_a_chapter_that_starts_inside_a_paragraph_cuts_it_there() -> None:
    book = opened(paragraphs("a" * 50 + "b" * 50))

    assert offsets(chunks_of(book, chapters((0, 50), (50, 100)))) == [(0, 50), (50, 100)]


def test_no_chunk_crosses_a_file_of_the_epub() -> None:
    book = opened(paragraphs("a" * 100), paragraphs("b" * 100))

    chunks = chunks_of(book, chapters((0, 200)))

    assert offsets(chunks) == [(0, 100), (100, 200)]
    assert chunks[0].placement.xpoints.end.to_string() == "/body/DocFragment[1]/body/p/text().100"


def test_a_paragraph_longer_than_the_target_is_split_between_sentences() -> None:
    book = opened(paragraphs(SENTENCE * 39 + "The end."))

    chunks = chunks_of(book, {})

    assert offsets(chunks) == [(0, 795), (795, 1590), (1590, 2075)]
    assert all(chunk.text.startswith("Every one") for chunk in chunks)


def test_a_long_paragraph_is_split_at_its_own_sentences_wherever_it_lies() -> None:
    book = opened(paragraphs("a" * 815, SENTENCE * 20))

    assert offsets(chunks_of(book, {})) == [(0, 815), (815, 1610), (1610, 1874)]


def test_a_closing_quote_stays_with_its_sentence() -> None:
    quoted = "\u201c" + "aaaa " * 103 + "end.\u201d "
    chunks = chunks_of(opened(paragraphs(quoted * 3)), {})

    assert [chunk.text[:2] for chunk in chunks] == ["\u201ca", "\u201ca"]


def test_lines_of_a_long_paragraph_are_kept_whole() -> None:
    line = "a line of verse without a full stop"
    chunks = chunks_of(opened(f"<p>{f'{line}<br/>' * 60}</p>"), {})

    assert len(chunks) > 1
    assert all(chunk.text.startswith("a line") for chunk in chunks)


def test_a_sentence_longer_than_the_target_is_split_between_words() -> None:
    book = opened(paragraphs("word " * 399 + "end"))

    chunks = chunks_of(book, {})

    assert offsets(chunks) == [(0, 820), (820, 1640), (1640, 1998)]
    assert [chunk.text[:4] for chunk in chunks] == ["word"] * 3


def test_text_without_spaces_is_split_at_the_target() -> None:
    assert offsets(chunks_of(opened(paragraphs("x" * 1000)), {})) == [(0, 820), (820, 1000)]


@pytest.mark.parametrize("body", ["", "<p>\u00a0</p>", '<img src="cover.jpg" alt=""/>'])
def test_a_book_with_no_text_gives_no_chunks(body: str) -> None:
    assert chunks_of(opened(body), {}) == []


def test_a_book_without_a_text_document_gives_no_chunks() -> None:
    images_only = build_epub(
        '<item id="page" href="page.svg" media-type="image/svg+xml"/>',
        '<itemref idref="page"/>',
        files=("page.svg",),
    )

    assert chunks_of(CrossbillLocationBookOpener().open(images_only), {}) == []


def test_a_blank_stretch_between_chapters_has_no_chunk() -> None:
    book = opened(paragraphs("a" * 10, "\u00a0", "b" * 10))

    assert offsets(chunks_of(book, chapters((0, 10), (10, 11), (11, 21)))) == [(0, 10), (11, 21)]


def test_the_xpoints_of_every_chunk_lead_back_to_its_offsets_and_text() -> None:
    # The space between two elements is a text node of its own, which no xpoint names.
    inline = "".join(f"<b>{'a' * 300}.</b> <i>{'b' * 300}.</i> " for _ in range(4))
    book = opened(f"<p>{inline}</p>", paragraphs(*[SENTENCE] * 40), "<div/>", paragraphs("End."))

    chunks = chunks_of(book, {})

    assert len(chunks) > 4
    for chunk in chunks:
        assert book.range_of(chunk.placement.xpoints) == chunk.placement.offsets
        assert book.text_of(chunk.placement.offsets) == chunk.text
    gaps = [
        CharacterRange(before.placement.offsets.end, after.placement.offsets.start)
        for before, after in pairwise(chunks)
    ]
    assert chunks[0].placement.offsets.start == CharacterOffset(0)
    assert chunks[-1].placement.offsets.end == book.total_characters
    assert all(not book.text_of(gap).strip() for gap in gaps)
