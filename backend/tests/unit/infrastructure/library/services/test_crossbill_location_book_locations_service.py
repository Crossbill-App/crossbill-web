"""Character Offsets of a hand-built book, counted as rendered text.

The book is one document: "Call me Ishmael." (16 characters once the
whitespace run inside it collapses) then "Some years ago" (14).
"""

import pytest

from src.application.library.locations import LinkTarget
from src.application.library.protocols.book_locations_service import BookLocations
from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange
from src.domain.library.exceptions import UnreadableEpubError
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocationsService,
)
from tests.epub_builders import build_epub, xhtml_document

BODY = "<p>Call  me\n  Ishmael.</p>\n  <p>Some years ago</p>"


def epub_of(body: str) -> bytes:
    return build_epub(
        '<item id="doc" href="doc.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="doc"/>',
        documents={"doc.xhtml": xhtml_document(body)},
    )


@pytest.fixture(scope="module")
def book() -> BookLocations:
    return CrossbillLocationBookLocationsService().open(epub_of(BODY))


def xpoint(path: str) -> XPoint:
    return XPoint.parse(f"/body/DocFragment[1]/body/{path}")


def test_the_length_counts_rendered_text_only(book: BookLocations) -> None:
    assert book.length == CharacterOffset(30)


def test_a_text_xpoint_is_counted_from_the_start_of_the_book(book: BookLocations) -> None:
    assert book.offset_of(xpoint("p[2]/text().5")) == CharacterOffset(21)


def test_an_offset_past_its_text_node_counts_as_the_end_of_it(book: BookLocations) -> None:
    assert book.offset_of(xpoint("p[1]/text().99")) == CharacterOffset(16)


def test_a_range_spans_the_characters_between_its_xpoints(book: BookLocations) -> None:
    span = XPointRange(xpoint("p[1]/text().5"), xpoint("p[2]/text().4"))

    assert book.range_of(span) == CharacterRange(CharacterOffset(5), CharacterOffset(20))


def test_an_xpoint_the_book_lacks_has_no_offset(book: BookLocations) -> None:
    assert book.offset_of(xpoint("p[3]/text().0")) is None
    assert book.offset_of(XPoint.parse("/body/DocFragment[2]/body/p/text().0")) is None
    assert book.range_of(XPointRange(xpoint("p[1]"), xpoint("p[9]"))) is None


@pytest.mark.parametrize("spelling", ["", "not an xpoint", "/body/DocFragment[1]/body/p_1"])
def test_an_xpoint_the_library_cannot_read_names_no_place(
    book: BookLocations, spelling: str
) -> None:
    unreadable = XPoint.parse(spelling)
    readable = xpoint("p[1]/text().0")

    assert book.offset_of(unreadable) is None
    assert book.range_of(XPointRange(readable, unreadable)) is None
    assert book.locator_of(XPointRange(unreadable, readable)) is None
    assert book.caret_locator_of(unreadable) is None


def test_a_range_that_ends_before_it_starts_has_no_offsets(book: BookLocations) -> None:
    assert book.range_of(XPointRange(xpoint("p[2]/text().0"), xpoint("p[1]/text().0"))) is None


def characters(start: int, end: int) -> CharacterRange:
    return CharacterRange(CharacterOffset(start), CharacterOffset(end))


def test_the_text_of_a_range_collapses_its_whitespace(book: BookLocations) -> None:
    assert book.text_of(characters(5, 15)) == "me Ishmael"


def test_the_text_of_a_range_has_one_newline_between_blocks(book: BookLocations) -> None:
    assert book.text_of(characters(8, 20)) == "Ishmael.\nSome"


def test_an_empty_range_has_no_text(book: BookLocations) -> None:
    assert book.text_of(characters(5, 5)) == ""


def test_the_text_of_a_range_runs_on_into_the_next_spine_document() -> None:
    two_documents = build_epub(
        '<item id="one" href="one.xhtml" media-type="application/xhtml+xml"/>'
        '<item id="two" href="two.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="one"/><itemref idref="two"/>',
        documents={
            "one.xhtml": xhtml_document("<p>Call me Ishmael.</p>"),
            "two.xhtml": xhtml_document("<p>Some years ago</p>"),
        },
    )
    book = CrossbillLocationBookLocationsService().open(two_documents)

    assert book.text_of(characters(8, 20)) == "Ishmael.\nSome"


def test_a_spine_document_that_is_not_well_formed_is_unreadable() -> None:
    with pytest.raises(UnreadableEpubError):
        CrossbillLocationBookLocationsService().open(epub_of("<p>Call me Ishmael.</body>"))


def test_a_link_leads_to_the_start_of_the_element_its_fragment_names() -> None:
    linked = CrossbillLocationBookLocationsService().open(
        epub_of('<p>Call me Ishmael.</p><h2 id="loomings">Loomings</h2>')
    )

    assert linked.target_of("doc.xhtml#loomings") == LinkTarget(
        XPoint.parse("/body/DocFragment/body/h2"), CharacterOffset(16)
    )
    assert linked.target_of("doc.xhtml") == LinkTarget(
        XPoint.parse("/body/DocFragment/body"), CharacterOffset(0)
    )


def test_a_link_to_a_document_outside_the_reading_order_leads_nowhere(book: BookLocations) -> None:
    assert book.target_of("other.xhtml#loomings") is None


def test_a_link_to_an_element_no_xpoint_can_name_leads_to_the_start_of_its_document() -> None:
    linked = CrossbillLocationBookLocationsService().open(
        epub_of('<p>Call me Ishmael.</p><my_tag id="odd">Loomings</my_tag>')
    )

    assert linked.target_of("doc.xhtml#odd") == LinkTarget(
        XPoint.parse("/body/DocFragment/body"), CharacterOffset(0)
    )
