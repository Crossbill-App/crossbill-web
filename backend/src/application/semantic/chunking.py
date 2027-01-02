"""How a Book's text is cut into Chunks."""

import re
from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from itertools import pairwise

from src.application.library.protocols.book_opener import OpenedBook
from src.domain.common.value_objects import ChapterId, CharacterOffset, CharacterRange, Placement
from src.domain.library.services.chapter_offsets import chapter_at

#: Raise it with every change that cuts a Book differently, so that Books are indexed again.
CHUNKING_VERSION = 1

# 200 tokens of 4.1 characters, as bge-m3 counts them in English and Finnish text.
_TARGET_LENGTH = 820

_SENTENCE_END = re.compile(r"[.!?…]+[\"'”’»)\]]*\s+|\n")  # noqa: RUF001


@dataclass(frozen=True)
class Chunk:
    """A stretch of a Book's text within one file of the EPUB and at most one Chapter."""

    chapter_id: ChapterId | None
    placement: Placement
    text: str


def chunks_of(opened_book: OpenedBook, chapters: Mapping[ChapterId, CharacterRange]) -> list[Chunk]:
    """The Book's Chunks in order, covering all its text except blank stretches.

    Each Chapter comes with the offsets of its own text, without its sub-chapters'.

    Raises:
        UnplaceableTextError: If no xpoint can name the start or the end of a Chunk.
    """
    whole = CharacterRange(CharacterOffset(0), opened_book.total_characters)
    chapter_edges = {edge for own in chapters.values() for edge in (own.start, own.end)}
    # A range across two files has no Locator, so a citation of it could not be opened.
    hard_edges = sorted(chapter_edges.union(opened_book.document_edges))
    block_edges = opened_book.block_edges
    return [
        _chunk(opened_book, chapter_at(chapters, stretch.start), characters)
        for stretch in _split(whole, hard_edges)
        for characters in _merged(_units(opened_book, _split(stretch, block_edges)))
        if opened_book.text_of(characters).strip()
    ]


def _chunk(
    opened_book: OpenedBook, chapter_id: ChapterId | None, characters: CharacterRange
) -> Chunk:
    placement = opened_book.placement_of(characters)
    return Chunk(chapter_id, placement, opened_book.text_of(placement.offsets))


def _split(
    characters: CharacterRange, edges_in_order: Sequence[CharacterOffset]
) -> list[CharacterRange]:
    """The characters cut at each edge inside them."""
    first = bisect_right(edges_in_order, characters.start)
    last = bisect_left(edges_in_order, characters.end)
    bounds = [characters.start, *edges_in_order[first:last], characters.end]
    return [CharacterRange(start, end) for start, end in pairwise(bounds) if start < end]


def _units(
    opened_book: OpenedBook, paragraphs: Iterable[CharacterRange]
) -> Iterator[CharacterRange]:
    """What is merged whole: each paragraph, or the pieces of one longer than the target."""
    for paragraph in paragraphs:
        if paragraph.length <= _TARGET_LENGTH:
            yield paragraph
        else:
            # No block edge lies inside a paragraph, so its text has one character per offset.
            start = paragraph.start.value
            edges = _piece_edges(opened_book.text_of(paragraph))
            yield from _split(paragraph, [CharacterOffset(start + edge) for edge in edges])


def _piece_edges(text: str) -> Iterator[int]:
    """Where the sentences of the text end, and the words that split one longer than the
    target."""
    sentence_ends = [match.end() for match in _SENTENCE_END.finditer(text)]
    start = 0
    for end in [*sentence_ends, len(text)]:
        while end - start > _TARGET_LENGTH:
            start = _last_word_edge(text, start, start + _TARGET_LENGTH)
            yield start
        start = end
        yield end


def _last_word_edge(text: str, start: int, limit: int) -> int:
    """The last place up to the limit where a word starts, or the limit if there is none."""
    return next((edge for edge in range(limit, start, -1) if text[edge - 1].isspace()), limit)


def _merged(units: Iterable[CharacterRange]) -> Iterator[CharacterRange]:
    """Neighbouring units joined, each result ending where its length is nearest the target."""
    current, *following = units
    for unit in following:
        joined = CharacterRange(current.start, unit.end)
        if abs(joined.length - _TARGET_LENGTH) <= abs(current.length - _TARGET_LENGTH):
            current = joined
        else:
            yield current
            current = unit
    yield current
