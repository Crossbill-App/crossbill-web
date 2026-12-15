"""The Readium book-locations adapter: stored xpoints to Readium Locators and
back, through crossbill-location.

It needs no mocking to exercise: EPUB bytes in, Locators out and back, with the
real parse and the real locator maths in between.

The fixture book is ``tests/fixtures/minimal.epub``: two chapters, ``<em>``
nested inside a paragraph, and one sentence repeated in two paragraphs of
chapter one, which is what makes ``text.before`` / ``text.after`` load-bearing.
"""

import io
import struct
import zipfile

import pytest

from src.application.web_reader.locators import (
    Locator,
    LocatorLocations,
    LocatorNotFoundError,
    LocatorText,
    PlacementConfidence,
)
from src.application.web_reader.protocols.readium_book_locations import ReadiumBookLocations
from src.domain.common.value_objects import CharacterOffset
from src.domain.common.value_objects.xpoint import XPoint, XPointRange
from src.domain.library.exceptions import UnreadableEpubError
from src.infrastructure.web_reader.services.crossbill_location_readium_book_locations_service import (
    CrossbillLocationReadiumBookLocationsService,
)
from tests.epub_builders import with_member
from tests.readium_helpers import fixture_bytes

# The second of the two identical paragraphs in chapter one. A locator built
# from it must name p[3], not p[1].
REPEATED_SENTENCE = XPointRange.parse(
    "/body/DocFragment[1]/body/div/p[3]/text().0",
    "/body/DocFragment[1]/body/div/p[3]/text().32",
)
REPEATED_SENTENCE_TEXT = "The lantern went out at midnight"

# The text abutting the *second* occurrence on either side, and nowhere abutting
# the first: whichever of the two a Locator carries has to decide the match.
BEFORE_SECOND = "twice, and meant it both times."
AFTER_SECOND = ". Nothing else in the house moved"

UNIQUE_SENTENCE = "Nothing else in the house moved"
MISSPELLED_SENTENCE = "The lantern went out at midnite."

# From the start of p[3] to the end of p[4]: two blocks of chapter one.
TWO_PARAGRAPHS = XPointRange.parse(
    "/body/DocFragment[1]/body/div/p[3]/text().0",
    "/body/DocFragment[1]/body/div/p[4]/text().31",
)

NESTED_EMPHASIS = XPointRange.parse(
    "/body/DocFragment[1]/body/div/p[2]/em/text().0",
    "/body/DocFragment[1]/body/div/p[2]/em/text().17",
)

# Starts in the text before the ``<em>`` and ends in the text after it, so the end
# names the paragraph's *second* text node.
SPANNING_EMPHASIS = XPointRange.parse(
    "/body/DocFragment[1]/body/div/p[2]/text().4",
    "/body/DocFragment[1]/body/div/p[2]/text()[2].6",
)
SPANNING_EMPHASIS_TEXT = "wrote the same sentence twice"

MISSING_SPINE_DOCUMENT = XPointRange.parse(
    "/body/DocFragment[9]/body/div/p[1]/text().0",
    "/body/DocFragment[9]/body/div/p[1]/text().5",
)

# From chapter one into chapter two: no one resource holds it.
ACROSS_CHAPTERS = XPointRange.parse(
    "/body/DocFragment[1]/body/div/p[3]/text().0",
    "/body/DocFragment[2]/body/div/p[1]/text().8",
)

CHAPTER_TWO_CARET = XPoint.parse("/body/DocFragment[2]/body/div/p[1]/text().8")

# A caret at offset 0 serializes without its ``/text().0``, which is the ordinary
# shape of a KOReader caret and the one an element-boundary range would mistake.
PARAGRAPH_START = XPoint.parse("/body/DocFragment[2]/body/div/p[1]/text().0")

# crengine before DOM version 20200223 wrapped runs in boxing elements, and
# devices still hold highlights written against that DOM.
BOXED_CARET = XPoint.parse("/body/DocFragment[1]/body/autoBoxing[1]/p/text().0")


def with_corrupt_stream(epub: bytes, member: str) -> bytes:
    """Return the archive with one member's compressed bytes flipped.

    The zip index stays intact, so the member fails when it is decompressed
    rather than when the archive is opened -- which is where a real EPUB with a
    damaged stream fails too.
    """
    entry = zipfile.ZipFile(io.BytesIO(epub)).getinfo(member)
    data = bytearray(epub)
    header = entry.header_offset
    name_length, extra_length = struct.unpack("<HH", data[header + 26 : header + 30])
    start = header + 30 + name_length + extra_length
    for index in range(start, start + entry.compress_size):
        data[index] ^= 0xFF
    return bytes(data)


def chapter_one_locator(
    before: str | None = None,
    highlight: str | None = None,
    after: str | None = None,
    href: str = "OEBPS/chapter1.xhtml",
) -> Locator:
    """A Locator into chapter one carrying only the quote given, as a browser sends one."""
    return Locator(
        href=href,
        type="application/xhtml+xml",
        text=LocatorText(before=before, highlight=highlight, after=after),
    )


def chapter_two_at(progression: float) -> Locator:
    """A Locator with no text, as a page turn in a reflowable book sends one."""
    return Locator(
        href="OEBPS/chapter2.xhtml",
        type="application/xhtml+xml",
        locations=LocatorLocations(progression=progression),
    )


@pytest.fixture(scope="module")
def epub() -> bytes:
    return fixture_bytes("minimal")


@pytest.fixture(scope="module")
def book(epub: bytes) -> ReadiumBookLocations:
    return CrossbillLocationReadiumBookLocationsService().open(epub)


def derived(book: ReadiumBookLocations, xpoints: XPointRange) -> Locator:
    locator = book.locator_of(xpoints)
    assert locator is not None
    return locator


def caret(book: ReadiumBookLocations, xpoint: XPoint) -> Locator:
    locator = book.caret_locator_of(xpoint)
    assert locator is not None
    return locator


class TestXPointToLocator:
    def test_a_range_becomes_a_locator_quoting_the_highlighted_text(
        self, book: ReadiumBookLocations
    ) -> None:
        locator = derived(book, REPEATED_SENTENCE)

        assert locator.href == "OEBPS/chapter1.xhtml"
        assert locator.type == "application/xhtml+xml"
        assert locator.text.highlight == REPEATED_SENTENCE_TEXT
        # #intro's children are h1, p, p, p, p, so the second of the two
        # identical paragraphs is nth-child(4).
        assert locator.locations.css_selector == "#intro > p:nth-child(4)"
        assert locator.text.before is not None
        assert locator.text.before.endswith(BEFORE_SECOND)

    def test_a_range_inside_inline_markup_selects_that_element(
        self, book: ReadiumBookLocations
    ) -> None:
        locator = derived(book, NESTED_EMPHASIS)

        assert locator.text.highlight == "the same sentence"
        assert locator.locations.css_selector == "#intro > p:nth-child(3) > em:nth-child(1)"

    def test_a_range_over_two_blocks_quotes_them_with_one_newline_between(
        self, book: ReadiumBookLocations
    ) -> None:
        """The rendered text, whitespace collapsed, not the document's own spacing."""
        locator = derived(book, TWO_PARAGRAPHS)

        assert locator.text.highlight == f"{REPEATED_SENTENCE_TEXT}.\n{UNIQUE_SENTENCE}"
        assert locator.locations.css_selector == "#intro"

    def test_a_single_position_is_a_caret_with_context_but_no_quote(
        self, book: ReadiumBookLocations
    ) -> None:
        locator = caret(book, CHAPTER_TWO_CARET)

        assert locator.href == "OEBPS/chapter2.xhtml"
        assert locator.text.highlight == ""
        assert locator.text.before is not None
        assert locator.text.before.endswith("Morning ")
        assert locator.text.after is not None
        assert locator.text.after.startswith("arrived without ceremony.")
        assert locator.locations.progression is not None
        assert 0.0 < locator.locations.progression < 1.0

    def test_a_position_at_the_start_of_a_paragraph_is_a_caret_too(
        self, book: ReadiumBookLocations
    ) -> None:
        locator = caret(book, PARAGRAPH_START)

        assert locator.text.highlight == ""
        assert locator.text.after is not None
        assert locator.text.after.startswith("Morning arrived without ceremony.")


class TestReadiumJsonShape:
    def test_a_derived_locator_serializes_with_camel_case_keys(
        self, book: ReadiumBookLocations
    ) -> None:
        locator = derived(book, REPEATED_SENTENCE)

        payload = locator.to_dict()

        assert payload["href"] == "OEBPS/chapter1.xhtml"
        assert payload["locations"] == {
            "progression": locator.locations.progression,
            "cssSelector": "#intro > p:nth-child(4)",
        }
        assert payload["text"] == {  # pyright: ignore[reportUnknownMemberType]
            "before": locator.text.before,
            "highlight": REPEATED_SENTENCE_TEXT,
            "after": locator.text.after,
        }

    def test_a_caret_serializes_its_empty_highlight(self, book: ReadiumBookLocations) -> None:
        locator = caret(book, CHAPTER_TWO_CARET)

        assert locator.to_dict()["text"] == {  # pyright: ignore[reportUnknownMemberType]
            "before": locator.text.before,
            "highlight": "",
            "after": locator.text.after,
        }

    def test_unset_fields_are_absent_rather_than_null(self) -> None:
        bare = Locator(href="OEBPS/chapter1.xhtml", type="application/xhtml+xml")

        assert bare.to_dict() == {"href": "OEBPS/chapter1.xhtml", "type": "application/xhtml+xml"}

    def test_a_progression_at_the_start_of_a_resource_is_serialized(self) -> None:
        assert LocatorLocations(progression=0.0).to_dict() == {"progression": 0.0}


class TestXPointToLocatorFailure:
    def test_a_range_naming_a_missing_spine_document_is_none(
        self, book: ReadiumBookLocations
    ) -> None:
        assert book.locator_of(MISSING_SPINE_DOCUMENT) is None

    def test_a_range_across_two_resources_is_none(self, book: ReadiumBookLocations) -> None:
        """A Locator names one resource, so no Locator holds both ends."""
        assert book.locator_of(ACROSS_CHAPTERS) is None

    def test_a_caret_the_book_does_not_hold_is_none(self, book: ReadiumBookLocations) -> None:
        nowhere = XPoint.parse("/body/DocFragment[1]/body/div/p[99]/text().0")

        assert book.caret_locator_of(nowhere) is None

    def test_an_xpoint_into_an_older_dom_is_none(self, book: ReadiumBookLocations) -> None:
        assert book.caret_locator_of(BOXED_CARET) is None

    @pytest.mark.parametrize("spelling", ["", "not an xpoint", "/body/DocFragment[1]/body/p_1"])
    def test_an_xpoint_the_library_cannot_read_is_none(
        self, book: ReadiumBookLocations, spelling: str
    ) -> None:
        unreadable = XPoint.parse(spelling)

        assert book.locator_of(XPointRange(unreadable, CHAPTER_TWO_CARET)) is None
        assert book.caret_locator_of(unreadable) is None


class TestUnreadableEpub:
    def test_bytes_that_are_not_an_epub_cannot_be_opened(self) -> None:
        with pytest.raises(UnreadableEpubError):
            CrossbillLocationReadiumBookLocationsService().open(b"not a zip archive at all")

    def test_an_archive_whose_container_is_damaged_cannot_be_opened(self, epub: bytes) -> None:
        broken = with_corrupt_stream(epub, "META-INF/container.xml")

        with pytest.raises(UnreadableEpubError):
            CrossbillLocationReadiumBookLocationsService().open(broken)

    def test_one_damaged_document_makes_the_whole_book_unreadable(self, epub: bytes) -> None:
        """Every document is parsed when the book is opened, so no position is placed
        against a book with a document missing from its count."""
        broken = with_corrupt_stream(epub, "OEBPS/chapter1.xhtml")

        with pytest.raises(UnreadableEpubError):
            CrossbillLocationReadiumBookLocationsService().open(broken)

    def test_a_document_that_is_not_xml_makes_the_whole_book_unreadable(self, epub: bytes) -> None:
        broken = with_member(epub, "OEBPS/chapter1.xhtml", lambda _: b"plain text, not markup")

        with pytest.raises(UnreadableEpubError):
            CrossbillLocationReadiumBookLocationsService().open(broken)


class TestLocatorToPlacement:
    def test_a_derived_locator_round_trips_to_the_range_it_came_from(
        self, book: ReadiumBookLocations
    ) -> None:
        placed = book.place(derived(book, REPEATED_SENTENCE))

        assert placed.placement.xpoints == REPEATED_SENTENCE
        assert placed.placement.xpoints.start.to_string() == REPEATED_SENTENCE.start.to_string()
        assert placed.placement.offsets == book.range_of(REPEATED_SENTENCE)
        assert placed.confidence is PlacementConfidence.EXACT

    def test_xpoints_are_written_in_crengines_spelling(self, book: ReadiumBookLocations) -> None:
        """``text()`` takes an index only where its element has more than one text node."""
        spanning = derived(book, SPANNING_EMPHASIS)
        assert spanning.text.highlight == SPANNING_EMPHASIS_TEXT

        placed = book.place(spanning)

        assert (
            placed.placement.xpoints.start.to_string()
            == "/body/DocFragment[1]/body/div/p[2]/text()[1].4"
        )
        assert (
            placed.placement.xpoints.end.to_string()
            == "/body/DocFragment[1]/body/div/p[2]/text()[2].6"
        )
        assert placed.confidence is PlacementConfidence.EXACT

    def test_a_caret_locator_round_trips_to_the_position_it_came_from(
        self, book: ReadiumBookLocations
    ) -> None:
        """A caret has no quote, only the two contexts meeting at it."""
        placed = book.place(caret(book, CHAPTER_TWO_CARET))

        assert placed.placement.xpoints.start == placed.placement.xpoints.end == CHAPTER_TWO_CARET
        assert (
            placed.placement.offsets.start
            == placed.placement.offsets.end
            == book.offset_of(CHAPTER_TWO_CARET)
        )
        assert placed.confidence is PlacementConfidence.EXACT

    def test_leading_context_decides_which_occurrence_of_the_sentence_wins(
        self, book: ReadiumBookLocations
    ) -> None:
        locator = chapter_one_locator(before=BEFORE_SECOND, highlight=REPEATED_SENTENCE_TEXT)

        placed = book.place(locator)

        assert placed.placement.xpoints == REPEATED_SENTENCE
        assert placed.confidence is PlacementConfidence.EXACT

    def test_trailing_context_decides_it_just_as_well(self, book: ReadiumBookLocations) -> None:
        locator = chapter_one_locator(highlight=REPEATED_SENTENCE_TEXT, after=AFTER_SECOND)

        placed = book.place(locator)

        assert placed.placement.xpoints == REPEATED_SENTENCE
        assert placed.confidence is PlacementConfidence.EXACT

    def test_the_same_quote_with_no_context_lands_on_the_first_occurrence(
        self, book: ReadiumBookLocations
    ) -> None:
        """What the two context tests above are measured against."""
        placed = book.place(chapter_one_locator(highlight=REPEATED_SENTENCE_TEXT))

        assert placed.placement.xpoints.start.to_string().startswith(
            "/body/DocFragment[1]/body/div/p[1]/"
        )
        assert placed.confidence is PlacementConfidence.AMBIGUOUS

    def test_a_quote_that_occurs_once_is_exact_without_context(
        self, book: ReadiumBookLocations
    ) -> None:
        placed = book.place(chapter_one_locator(highlight=UNIQUE_SENTENCE))

        assert placed.placement.xpoints.start.to_string().startswith(
            "/body/DocFragment[1]/body/div/p[4]/"
        )
        assert placed.confidence is PlacementConfidence.EXACT

    def test_the_css_selector_does_not_narrow_where_a_quote_may_land(
        self, book: ReadiumBookLocations
    ) -> None:
        # #intro's children are h1, p, p, p, p, so the second occurrence is nth-child(4).
        scoped = Locator(
            href="OEBPS/chapter1.xhtml",
            type="application/xhtml+xml",
            locations=LocatorLocations(css_selector="#intro > p:nth-child(4)"),
            text=LocatorText(highlight=REPEATED_SENTENCE_TEXT),
        )

        placed = book.place(scoped)

        assert placed.placement.xpoints.start.to_string().startswith(
            "/body/DocFragment[1]/body/div/p[1]/"
        )
        assert placed.confidence is PlacementConfidence.AMBIGUOUS

    def test_a_textless_locator_is_placed_by_its_progression(
        self, book: ReadiumBookLocations
    ) -> None:
        start = book.place(chapter_two_at(0.0))
        end = book.place(chapter_two_at(1.0))

        halfway = book.place(chapter_two_at(0.5))

        assert halfway.placement.xpoints.start.to_string().startswith("/body/DocFragment[2]/")
        assert halfway.placement.xpoints.start == halfway.placement.xpoints.end
        assert halfway.placement.offsets.start == CharacterOffset(
            (start.placement.offsets.start.value + end.placement.offsets.start.value) // 2
        )
        assert halfway.confidence is PlacementConfidence.APPROXIMATE

    def test_a_progression_at_the_end_lands_in_the_last_paragraph(
        self, book: ReadiumBookLocations
    ) -> None:
        placed = book.place(chapter_two_at(1.0))

        assert placed.placement.xpoints.start.to_string().startswith(
            "/body/DocFragment[2]/body/div/p[2]/"
        )

    def test_a_progression_below_zero_lands_where_the_resource_begins(
        self, book: ReadiumBookLocations
    ) -> None:
        placed = book.place(chapter_two_at(-0.5))

        assert placed.placement.xpoints == book.place(chapter_two_at(0.0)).placement.xpoints
        assert placed.placement.xpoints.start.to_string().startswith(
            "/body/DocFragment[2]/body/div/h1/"
        )


class TestLocatorToPlacementFailure:
    def test_a_locator_naming_no_resource_of_this_book_is_not_found(
        self, book: ReadiumBookLocations
    ) -> None:
        elsewhere = chapter_one_locator(
            highlight=REPEATED_SENTENCE_TEXT, href="OEBPS/chapter9.xhtml"
        )

        with pytest.raises(LocatorNotFoundError, match="Cannot place locator"):
            book.place(elsewhere)

    def test_a_bare_file_name_names_no_resource(self, book: ReadiumBookLocations) -> None:
        """The href is the container path; a suffix of it is not matched."""
        bare_name = chapter_one_locator(highlight=UNIQUE_SENTENCE, href="chapter1.xhtml")

        with pytest.raises(LocatorNotFoundError):
            book.place(bare_name)

    def test_a_quote_that_is_nowhere_in_the_book_is_not_found(
        self, book: ReadiumBookLocations
    ) -> None:
        absent = chapter_one_locator(highlight="a phrase this book has never contained anywhere")

        with pytest.raises(LocatorNotFoundError):
            book.place(absent)

    def test_a_misspelled_quote_is_not_found_rather_than_matched_fuzzily(
        self, book: ReadiumBookLocations
    ) -> None:
        with pytest.raises(LocatorNotFoundError):
            book.place(chapter_one_locator(highlight=MISSPELLED_SENTENCE))

    def test_a_locator_with_neither_quote_nor_progression_is_not_found(
        self, book: ReadiumBookLocations
    ) -> None:
        with pytest.raises(LocatorNotFoundError):
            book.place(Locator(href="OEBPS/chapter1.xhtml", type="application/xhtml+xml"))

    def test_a_quote_of_only_whitespace_counts_as_no_quote(
        self, book: ReadiumBookLocations
    ) -> None:
        with pytest.raises(LocatorNotFoundError):
            book.place(chapter_one_locator(before="\n  ", highlight="   ", after=" "))

    def test_an_element_alone_places_nothing(self, book: ReadiumBookLocations) -> None:
        """No element fallback: ``cssSelector`` and ``fragments`` are ignored."""
        element_only = Locator(
            href="OEBPS/chapter1.xhtml",
            type="application/xhtml+xml",
            locations=LocatorLocations(
                css_selector="#intro > p:nth-child(4)", fragments=("#intro",)
            ),
        )

        with pytest.raises(LocatorNotFoundError):
            book.place(element_only)

    @pytest.mark.parametrize("progression", [float("nan"), float("inf"), float("-inf")])
    def test_a_non_finite_progression_places_nothing(
        self, book: ReadiumBookLocations, progression: float
    ) -> None:
        """Read as no evidence rather than clamped, which would resume at a place
        the reader never was."""
        with pytest.raises(LocatorNotFoundError):
            book.place(chapter_two_at(progression))

    def test_a_textless_locator_naming_no_resource_is_not_found(
        self, book: ReadiumBookLocations
    ) -> None:
        locator = Locator(
            href="OEBPS/chapter9.xhtml",
            type="application/xhtml+xml",
            locations=LocatorLocations(progression=0.5),
        )

        with pytest.raises(LocatorNotFoundError):
            book.place(locator)
