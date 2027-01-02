"""Character Offsets of a hand-built book, counted as rendered text.

The book is one document: "Call me Ishmael." (16 characters once the
whitespace run inside it collapses) then "Some years ago" (14).
"""

import pytest

from src.application.library.protocols.book_opener import OpenedBook
from src.domain.common.value_objects import (
    Caret,
    CharacterOffset,
    CharacterRange,
    Placement,
    XPoint,
    XPointRange,
)
from src.domain.library.exceptions import UnplaceableTextError, UnreadableEpubError
from src.infrastructure.library.services.crossbill_location_book_opener import (
    CrossbillLocationBookOpener,
)
from tests.epub_builders import build_epub, epub_of_bodies, with_member, xhtml_document

BODY = "<p>Call  me\n  Ishmael.</p>\n  <p>Some years ago</p>"


def epub_of(body: str) -> bytes:
    return build_epub(
        '<item id="doc" href="doc.xhtml" media-type="application/xhtml+xml"/>',
        '<itemref idref="doc"/>',
        documents={"doc.xhtml": xhtml_document(body)},
    )


@pytest.fixture(scope="module")
def book() -> OpenedBook:
    return CrossbillLocationBookOpener().open(epub_of(BODY))


def xpoint(path: str) -> XPoint:
    return XPoint.parse(f"/body/DocFragment[1]/body/{path}")


def test_total_characters_counts_rendered_text_only(book: OpenedBook) -> None:
    assert book.total_characters == CharacterOffset(30)


def test_a_text_xpoint_is_counted_from_the_start_of_the_book(book: OpenedBook) -> None:
    assert book.offset_of(xpoint("p[2]/text().5")) == CharacterOffset(21)


def test_an_offset_past_its_text_node_counts_as_the_end_of_it(book: OpenedBook) -> None:
    assert book.offset_of(xpoint("p[1]/text().99")) == CharacterOffset(16)


def test_a_range_spans_the_characters_between_its_xpoints(book: OpenedBook) -> None:
    span = XPointRange(xpoint("p[1]/text().5"), xpoint("p[2]/text().4"))

    assert book.range_of(span) == CharacterRange(CharacterOffset(5), CharacterOffset(20))


def test_an_xpoint_the_book_lacks_has_no_offset(book: OpenedBook) -> None:
    assert book.offset_of(xpoint("p[3]/text().0")) is None
    assert book.offset_of(XPoint.parse("/body/DocFragment[2]/body/p/text().0")) is None
    assert book.range_of(XPointRange(xpoint("p[1]"), xpoint("p[9]"))) is None


@pytest.mark.parametrize("spelling", ["", "not an xpoint", "/body/DocFragment[1]/body/p_1"])
def test_an_xpoint_the_library_cannot_read_names_no_place(book: OpenedBook, spelling: str) -> None:
    unreadable = XPoint.parse(spelling)
    readable = xpoint("p[1]/text().0")

    assert book.offset_of(unreadable) is None
    assert book.range_of(XPointRange(readable, unreadable)) is None


def test_a_range_that_ends_before_it_starts_has_no_offsets(book: OpenedBook) -> None:
    assert book.range_of(XPointRange(xpoint("p[2]/text().0"), xpoint("p[1]/text().0"))) is None


def characters(start: int, end: int) -> CharacterRange:
    return CharacterRange(CharacterOffset(start), CharacterOffset(end))


def test_the_text_of_a_range_collapses_its_whitespace(book: OpenedBook) -> None:
    assert book.text_of(characters(5, 15)) == "me Ishmael"


def test_the_text_of_a_range_has_one_newline_between_blocks(book: OpenedBook) -> None:
    assert book.text_of(characters(8, 20)) == "Ishmael.\nSome"


def test_an_empty_range_has_no_text(book: OpenedBook) -> None:
    assert book.text_of(characters(5, 5)) == ""


def test_the_text_of_a_range_runs_on_into_the_next_spine_document() -> None:
    book = CrossbillLocationBookOpener().open(
        epub_of_bodies("<p>Call me Ishmael.</p>", "<p>Some years ago</p>")
    )

    assert book.text_of(characters(8, 20)) == "Ishmael.\nSome"


def test_a_spine_document_that_is_not_well_formed_is_unreadable() -> None:
    with pytest.raises(UnreadableEpubError):
        CrossbillLocationBookOpener().open(epub_of("<p>Call me Ishmael.</body>"))


def test_a_link_leads_to_the_start_of_the_element_its_fragment_names() -> None:
    linked = CrossbillLocationBookOpener().open(
        epub_of('<p>Call me Ishmael.</p><h2 id="loomings">Loomings</h2>')
    )

    assert linked.target_of("doc.xhtml#loomings") == Caret(
        XPoint.parse("/body/DocFragment/body/h2"), CharacterOffset(16)
    )
    assert linked.target_of("doc.xhtml") == Caret(
        XPoint.parse("/body/DocFragment/body"), CharacterOffset(0)
    )


def test_a_link_to_a_document_outside_the_reading_order_leads_nowhere(book: OpenedBook) -> None:
    assert book.target_of("other.xhtml#loomings") is None


def test_a_link_to_an_element_no_xpoint_can_name_leads_to_the_start_of_its_document() -> None:
    linked = CrossbillLocationBookOpener().open(
        epub_of('<p>Call me Ishmael.</p><my_tag id="odd">Loomings</my_tag>')
    )

    assert linked.target_of("doc.xhtml#odd") == Caret(
        XPoint.parse("/body/DocFragment/body"), CharacterOffset(0)
    )


def written(path: str) -> XPoint:
    """An xpoint as the library writes it in a book of one document."""
    return XPoint.parse(f"/body/DocFragment/body/{path}")


def test_a_placement_names_the_characters_by_xpoints_that_lead_back_to_them(
    book: OpenedBook,
) -> None:
    assert book.placement_of(characters(5, 20)) == Placement(
        XPointRange(written("p[1]/text().5"), written("p[2]/text().4")), characters(5, 20)
    )


def test_a_placement_leaves_out_blank_text_that_no_xpoint_names() -> None:
    spaced = CrossbillLocationBookOpener().open(epub_of("<p><b>Call</b> <i>me</i></p>"))

    assert spaced.placement_of(characters(0, 5)) == Placement(
        XPointRange(written("p/b/text().0"), written("p/b/text().4")), characters(0, 4)
    )


def test_text_in_an_element_no_xpoint_can_name_has_no_placement() -> None:
    odd = CrossbillLocationBookOpener().open(epub_of("<my_tag>Loomings</my_tag>"))

    with pytest.raises(UnplaceableTextError):
        odd.placement_of(characters(0, 8))


def test_a_placement_never_leaves_out_text_that_no_xpoint_names() -> None:
    outside_body = with_member(
        epub_of("<p>Call me</p>"),
        "doc.xhtml",
        lambda document: document.replace(b"</body>", b"</body>Ishmael"),
    )
    odd = CrossbillLocationBookOpener().open(outside_body)

    with pytest.raises(UnplaceableTextError):
        odd.placement_of(characters(0, 14))


def test_the_edges_between_spine_documents_are_block_edges_too() -> None:
    book = CrossbillLocationBookOpener().open(
        epub_of_bodies("<p>Call</p><p>me</p>", "<p>Ishmael</p><p>.</p>")
    )

    assert book.document_edges == [CharacterOffset(6)]
    assert book.block_edges == [CharacterOffset(4), CharacterOffset(6), CharacterOffset(13)]
