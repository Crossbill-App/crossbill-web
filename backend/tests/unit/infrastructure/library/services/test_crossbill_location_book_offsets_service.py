"""Character Offsets of a hand-built book, counted as rendered text.

The book is one document: "Call me Ishmael." (16 characters once the
whitespace run inside it collapses) then "Some years ago" (14).
"""

import pytest

from src.application.library.protocols.book_offsets_service import BookOffsets
from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange
from src.domain.library.exceptions import UnreadableEpubError
from src.infrastructure.library.services.crossbill_location_book_offsets_service import (
    CrossbillLocationBookOffsetsService,
)
from tests.epub_builders import build_epub

BODY = "<p>Call  me\n  Ishmael.</p>\n  <p>Some years ago</p>"


def epub_of(body: str) -> bytes:
    return build_epub(
        '<item id="doc" href="doc.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="doc"/>',
        documents={
            "doc.xhtml": '<?xml version="1.0" encoding="UTF-8"?>'
            f'<html xmlns="http://www.w3.org/1999/xhtml"><body>{body}</body></html>'
        },
    )


@pytest.fixture(scope="module")
def book() -> BookOffsets:
    return CrossbillLocationBookOffsetsService().open(epub_of(BODY))


def xpoint(path: str) -> XPoint:
    return XPoint.parse(f"/body/DocFragment[1]/body/{path}")


def test_the_length_counts_rendered_text_only(book: BookOffsets) -> None:
    assert book.length == CharacterOffset(30)


def test_a_text_xpoint_is_counted_from_the_start_of_the_book(book: BookOffsets) -> None:
    assert book.offset_of(xpoint("p[2]/text().5")) == CharacterOffset(21)


def test_an_offset_past_its_text_node_counts_as_the_end_of_it(book: BookOffsets) -> None:
    assert book.offset_of(xpoint("p[1]/text().99")) == CharacterOffset(16)


def test_an_xpoint_built_from_its_parts_resolves_like_its_spelling(book: BookOffsets) -> None:
    built = XPoint(doc_fragment_index=1, xpath="/body/p[2]", text_node_index=1, char_offset=5)

    assert book.offset_of(built) == CharacterOffset(21)


def test_a_range_spans_the_characters_between_its_xpoints(book: BookOffsets) -> None:
    span = XPointRange(xpoint("p[1]/text().5"), xpoint("p[2]/text().4"))

    assert book.range_of(span) == CharacterRange(CharacterOffset(5), CharacterOffset(20))


def test_an_xpoint_the_book_lacks_has_no_offset(book: BookOffsets) -> None:
    assert book.offset_of(xpoint("p[3]/text().0")) is None
    assert book.offset_of(XPoint.parse("/body/DocFragment[2]/body/p/text().0")) is None
    assert book.range_of(XPointRange(xpoint("p[1]"), xpoint("p[9]"))) is None


def test_an_xpoint_the_library_cannot_read_has_no_offset(book: BookOffsets) -> None:
    unreadable = XPoint(doc_fragment_index=1, xpath="/body/p_1", text_node_index=1, char_offset=0)

    assert book.offset_of(unreadable) is None


def test_a_range_that_ends_before_it_starts_has_no_offsets(book: BookOffsets) -> None:
    assert book.range_of(XPointRange(xpoint("p[2]/text().0"), xpoint("p[1]/text().0"))) is None


def test_a_spine_document_that_is_not_well_formed_is_unreadable() -> None:
    with pytest.raises(UnreadableEpubError):
        CrossbillLocationBookOffsetsService().open(epub_of("<p>Call me Ishmael.</body>"))
