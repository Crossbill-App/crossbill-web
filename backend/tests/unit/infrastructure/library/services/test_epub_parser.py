"""Tests for reading what an upload takes from an EPUB: its metadata, cover and table of contents.

A table of contents href is relative to the EPUB container root and percent-encoded
exactly once, so it names a file the way the book's text locations do.
"""

from pathlib import Path

import pytest

from src.application.library.parsed_epub import TocEntry
from src.domain.library.entities.epub_metadata import EpubMetadata
from src.domain.library.exceptions import InvalidEbookError
from src.infrastructure.library.services.epub_parser import parse_epub
from tests.epub_builders import (
    CHAPTER_ITEM,
    CHAPTER_SPINE,
    NAV_ITEM,
    build_epub,
    epub_with_nav,
    nav_document,
)

NESTED_TOC_EPUB = Path(__file__).parents[4] / "fixtures" / "nested_toc.epub"

NCX_ITEM = '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>'


def ncx_document(nav_points: str) -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
        f"<navMap>{nav_points}</navMap></ncx>"
    )


def nav_point(label: str, src: str, children: str = "") -> str:
    return (
        f"<navPoint><navLabel><text>{label}</text></navLabel>"
        f'<content src="{src}"/>{children}</navPoint>'
    )


class TestTheMetadataReadsAsKOReaderReadsIt:
    """The fields a book's KOReader identity is computed from."""

    def epub(self, extra_metadata: str = "", title: str | None = "Hand Built") -> bytes:
        return build_epub(
            CHAPTER_ITEM,
            CHAPTER_SPINE,
            files=("chapter1.xhtml",),
            extra_metadata=extra_metadata,
            title=title,
        )

    def test_every_creator_is_read_trimmed_in_document_order_and_blank_ones_dropped(
        self,
    ) -> None:
        content = self.epub(
            "<dc:creator> Author One </dc:creator><dc:creator> </dc:creator>"
            "<dc:creator>Author Two</dc:creator>"
        )

        metadata = parse_epub(content).metadata

        assert metadata == EpubMetadata(
            title="Hand Built", authors=("Author One", "Author Two"), language="en"
        )

    def test_a_book_with_no_creators_has_no_authors(self) -> None:
        assert parse_epub(self.epub()).metadata.authors == ()

    def test_a_book_with_no_title_has_none(self) -> None:
        assert parse_epub(self.epub(title=None)).metadata.title is None

    def test_bytes_that_are_not_an_archive_are_not_a_readable_epub(self) -> None:
        with pytest.raises(InvalidEbookError):
            parse_epub(b"not a zip")


class TestAnEpubCarriesTheTableOfContentsItStates:
    """The navigation document, or the NCX behind it, read into nested entries."""

    def test_a_navigation_document_is_read_entry_for_entry(self) -> None:
        parsed = parse_epub(NESTED_TOC_EPUB.read_bytes())

        assert parsed.metadata.title == "Kirjan Ääni"
        assert parsed.toc == (
            TocEntry(
                title="Part One",
                href="EPUB/text/chapter%201.xhtml",
                children=(
                    TocEntry("Chapter One", "EPUB/text/chapter%201.xhtml#sec1"),
                    TocEntry("Luku Ääni", "EPUB/text/luku-%C3%A4%C3%A4ni.xhtml"),
                ),
            ),
            TocEntry("Appendix", "EPUB/text/luku-%C3%A4%C3%A4ni.xhtml#loppu"),
        )

    def test_an_epub_carrying_both_is_read_from_its_navigation_document(self) -> None:
        content = build_epub(
            f"{CHAPTER_ITEM}{NAV_ITEM}{NCX_ITEM}",
            CHAPTER_SPINE,
            files=("chapter1.xhtml",),
            spine_toc="ncx",
            documents={
                "nav.xhtml": nav_document('<li><a href="chapter1.xhtml">From the nav</a></li>'),
                "toc.ncx": ncx_document(nav_point("From the NCX", "chapter1.xhtml")),
            },
        )

        assert parse_epub(content).toc == (TocEntry("From the nav", "chapter1.xhtml"),)

    def test_an_epub_stating_only_an_ncx_is_read_from_it(self) -> None:
        content = build_epub(
            f"{CHAPTER_ITEM}{NCX_ITEM}",
            CHAPTER_SPINE,
            files=("chapter1.xhtml",),
            spine_toc="ncx",
            documents={
                "toc.ncx": ncx_document(
                    nav_point(
                        "Part One",
                        "chapter1.xhtml",
                        nav_point("Chapter One", "chapter1.xhtml#sec1"),
                    )
                )
            },
        )

        assert parse_epub(content).toc == (
            TocEntry(
                "Part One",
                "chapter1.xhtml",
                (TocEntry("Chapter One", "chapter1.xhtml#sec1"),),
            ),
        )

    def test_an_epub_stating_neither_carries_no_table_of_contents(self) -> None:
        content = build_epub(CHAPTER_ITEM, CHAPTER_SPINE, files=("chapter1.xhtml",))

        assert parse_epub(content).toc == ()

    def test_a_spine_naming_an_empty_ncx_matches_no_item_at_all(self) -> None:
        # An item declaring no id carries the empty string, so an empty ``toc``
        # taken at face value would read the first of them as the NCX.
        content = build_epub(
            f'{CHAPTER_ITEM}<item href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
            CHAPTER_SPINE,
            files=("chapter1.xhtml",),
            spine_toc="",
            documents={"toc.ncx": ncx_document(nav_point("From the NCX", "chapter1.xhtml"))},
        )

        assert parse_epub(content).toc == ()

    def test_a_navigation_document_declaring_the_wrong_media_type_is_still_read(self) -> None:
        # ``properties="nav"`` names the navigation document by itself, and the
        # parse reads it as HTML whatever the manifest calls it.
        content = build_epub(
            f'{CHAPTER_ITEM}<item id="nav" href="nav.xhtml" media-type="text/html"'
            ' properties="nav"/>',
            CHAPTER_SPINE,
            files=("chapter1.xhtml",),
            documents={
                "nav.xhtml": nav_document('<li><a href="chapter1.xhtml">Chapter One</a></li>')
            },
        )

        assert parse_epub(content).toc == (TocEntry("Chapter One", "chapter1.xhtml"),)

    def test_an_ncx_point_missing_its_label_or_its_target_still_takes_its_place(self) -> None:
        content = build_epub(
            f"{CHAPTER_ITEM}{NCX_ITEM}",
            CHAPTER_SPINE,
            files=("chapter1.xhtml",),
            spine_toc="ncx",
            documents={
                "toc.ncx": ncx_document(
                    '<navPoint><content src="chapter1.xhtml"/></navPoint>'
                    "<navPoint><navLabel><text>Nowhere</text></navLabel></navPoint>"
                )
            },
        )

        assert parse_epub(content).toc == (
            TocEntry("", "chapter1.xhtml"),
            TocEntry("Nowhere", None),
        )

    def test_a_navigation_document_resolves_its_links_against_its_own_directory(self) -> None:
        content = build_epub(
            '<item id="ch1" href="text/chapter1.xhtml" media-type="application/xhtml+xml"/>'
            '<item id="nav" href="nav/toc.xhtml" media-type="application/xhtml+xml"'
            ' properties="nav"/>',
            CHAPTER_SPINE,
            files=("OEBPS/text/chapter1.xhtml",),
            opf_name="OEBPS/content.opf",
            documents={
                "OEBPS/nav/toc.xhtml": nav_document(
                    '<li><a href="../text/chapter1.xhtml">Chapter One</a></li>'
                )
            },
        )

        assert parse_epub(content).toc == (TocEntry("Chapter One", "OEBPS/text/chapter1.xhtml"),)


class TestANavigationEntryNamesSomethingTheEpubHolds:
    """An entry that cannot point anywhere still says where it sits."""

    def test_an_entry_pointing_outside_the_container_keeps_its_title_and_children(self) -> None:
        content = epub_with_nav(
            nav_document(
                '<li><a href="../secrets.xhtml">Outside</a>'
                '<ol><li><a href="chapter1.xhtml">Inside</a></li></ol></li>'
            )
        )

        assert parse_epub(content).toc == (
            TocEntry("Outside", None, (TocEntry("Inside", "chapter1.xhtml"),)),
        )

    def test_an_entry_linking_to_another_site_keeps_its_title_and_children(self) -> None:
        content = epub_with_nav(
            nav_document(
                '<li><a href="https://example.com/a.html">Elsewhere</a>'
                '<ol><li><a href="chapter1.xhtml">Inside</a></li></ol></li>'
            )
        )

        assert parse_epub(content).toc == (
            TocEntry("Elsewhere", None, (TocEntry("Inside", "chapter1.xhtml"),)),
        )

    def test_an_entry_linking_only_to_a_fragment_links_nowhere(self) -> None:
        content = epub_with_nav(
            nav_document(
                '<li><a href="#sec1">Somewhere in here</a>'
                '<ol><li><a href="chapter1.xhtml">Inside</a></li></ol></li>'
            )
        )

        assert parse_epub(content).toc == (
            TocEntry("Somewhere in here", None, (TocEntry("Inside", "chapter1.xhtml"),)),
        )

    def test_a_colon_after_the_first_path_segment_is_part_of_a_file_name(self) -> None:
        content = build_epub(
            f'<item id="ch1" href="text/a:b.xhtml" media-type="application/xhtml+xml"/>{NAV_ITEM}',
            CHAPTER_SPINE,
            files=("text/a:b.xhtml",),
            documents={
                "nav.xhtml": nav_document('<li><a href="text/a:b.xhtml">Chapter One</a></li>')
            },
        )

        assert parse_epub(content).toc == (TocEntry("Chapter One", "text/a%3Ab.xhtml"),)

    def test_an_unlinked_entry_with_children_is_kept_and_a_line_naming_nothing_is_not(self) -> None:
        content = epub_with_nav(
            nav_document(
                "<li><span>Part One</span>"
                '<ol><li><a href="chapter1.xhtml">Chapter One</a></li></ol></li>'
                "<li>Front matter</li>"
            )
        )

        assert parse_epub(content).toc == (
            TocEntry("Part One", None, (TocEntry("Chapter One", "chapter1.xhtml"),)),
        )


class TestTheMarkupAroundAnEntryDoesNotCostTheTableOfContents:
    """A navigation document is HTML, and carries whatever a publisher's toolchain left in it."""

    def test_a_comment_inside_an_entry_leaves_it_and_its_children_intact(self) -> None:
        content = epub_with_nav(
            nav_document(
                '<li><!-- generated --><a href="chapter1.xhtml">Part One</a>'
                '<ol><li><a href="chapter1.xhtml#sec1">Chapter One</a></li></ol></li>'
            )
        )

        assert parse_epub(content).toc == (
            TocEntry(
                "Part One",
                "chapter1.xhtml",
                (TocEntry("Chapter One", "chapter1.xhtml#sec1"),),
            ),
        )

    def test_an_entry_holding_nothing_but_its_children_is_titled_by_nothing(self) -> None:
        content = epub_with_nav(
            nav_document('<li><ol><li><a href="chapter1.xhtml">Chapter One</a></li></ol></li>')
        )

        assert parse_epub(content).toc == (
            TocEntry("", None, (TocEntry("Chapter One", "chapter1.xhtml"),)),
        )

    def test_a_navigation_type_naming_further_roles_still_names_the_table_of_contents(self) -> None:
        content = epub_with_nav(
            nav_document(
                '<li><a href="chapter1.xhtml">Chapter One</a></li>',
                attributes='epub:type="toc bodymatter"',
            )
        )

        assert parse_epub(content).toc == (TocEntry("Chapter One", "chapter1.xhtml"),)

    def test_another_nav_answering_to_toc_first_does_not_win_over_the_stated_one(self) -> None:
        content = epub_with_nav(
            nav_document(
                '<li><a href="chapter1.xhtml">From the toc nav</a></li>',
                preceded_by=(
                    '<nav epub:type="landmarks" id="toc"><ol>'
                    '<li><a href="chapter1.xhtml">From the landmarks nav</a></li></ol></nav>'
                ),
            )
        )

        assert parse_epub(content).toc == (TocEntry("From the toc nav", "chapter1.xhtml"),)


class TestNavigationThatCannotBeReadCostsTheTableOfContentsAlone:
    """Broken navigation reads as no table of contents rather than an unreadable EPUB."""

    def test_a_navigation_document_that_cannot_be_parsed_states_none(self) -> None:
        assert parse_epub(epub_with_nav("")).toc == ()

    def test_a_navigation_document_stating_no_table_of_contents_states_none(self) -> None:
        content = epub_with_nav(
            nav_document(
                '<li><a href="chapter1.xhtml">Start reading</a></li>',
                attributes='epub:type="landmarks"',
            )
        )

        assert parse_epub(content).toc == ()

    def test_a_navigation_document_the_archive_does_not_hold_states_none(self) -> None:
        content = build_epub(
            f"{CHAPTER_ITEM}{NAV_ITEM}", CHAPTER_SPINE, files=("chapter1.xhtml",), documents={}
        )

        assert parse_epub(content).toc == ()


COVER = b"cover image bytes"
COVER_ITEM = '<item id="cover-img" href="images/cover%20art.png" media-type="image/png"{}/>'
EPUB_2_COVER_META = '<meta name="cover" content="cover-img"/>'


class TestCover:
    def epub(self, cover_item: str = "", metadata: str = "", *, stored: bool = True) -> bytes:
        return build_epub(
            CHAPTER_ITEM + cover_item,
            CHAPTER_SPINE,
            files=("OEBPS/chapter1.xhtml",),
            extra_metadata=metadata,
            opf_name="OEBPS/content.opf",
            documents={"OEBPS/images/cover art.png": COVER.decode()} if stored else None,
        )

    def test_reads_the_item_marked_as_the_cover_image(self) -> None:
        content = self.epub(COVER_ITEM.format(' properties="cover-image"'))

        assert parse_epub(content).cover == COVER

    def test_reads_the_item_an_epub_2_cover_meta_names(self) -> None:
        assert parse_epub(self.epub(COVER_ITEM.format(""), EPUB_2_COVER_META)).cover == COVER

    def test_the_marked_item_wins_over_the_one_a_cover_meta_names(self) -> None:
        other = '<item id="other" href="chapter1.xhtml" media-type="image/png"/>'
        content = self.epub(
            COVER_ITEM.format(' properties="cover-image"') + other,
            '<meta name="cover" content="other"/>',
        )

        assert parse_epub(content).cover == COVER

    def test_an_image_nothing_names_as_the_cover_is_no_cover(self) -> None:
        assert parse_epub(self.epub(COVER_ITEM.format(""))).cover is None

    def test_a_cover_meta_naming_no_item_is_no_cover(self) -> None:
        assert parse_epub(self.epub(metadata=EPUB_2_COVER_META)).cover is None

    def test_a_cover_the_archive_does_not_hold_is_no_cover(self) -> None:
        content = self.epub(COVER_ITEM.format(' properties="cover-image"'), stored=False)

        assert parse_epub(content).cover is None

    def test_a_cover_that_cannot_be_read_is_no_cover_and_costs_nothing_else(self) -> None:
        content = self.epub(COVER_ITEM.format(' properties="cover-image"'))
        # Stored uncompressed, so changing a byte of it breaks the member's checksum.
        damaged = content.replace(COVER, COVER[:-1] + b"?")

        parsed = parse_epub(damaged)

        assert parsed.cover is None
        assert parsed.metadata.title == "Hand Built"
