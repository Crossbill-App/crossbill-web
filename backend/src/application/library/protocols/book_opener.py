"""Port for opening a book's EPUB and asking it about places: xpoints and Character Offsets."""

from collections.abc import Sequence
from typing import Protocol

from src.domain.common.value_objects import (
    Caret,
    CharacterOffset,
    CharacterRange,
    Placement,
    XPoint,
    XPointRange,
)


class OpenedBook(Protocol):
    """One opened book. Each method answers for one item and is synchronous CPU work."""

    @property
    def total_characters(self) -> CharacterOffset: ...

    @property
    def block_edges(self) -> Sequence[CharacterOffset]:
        """Where one block of text, such as a paragraph, meets the next, in order. The
        edges between spine documents are among them, the book's start and end are not."""
        ...

    @property
    def document_edges(self) -> Sequence[CharacterOffset]:
        """Where the text of one spine document meets that of the next, in order."""
        ...

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        """The offset the xpoint names, or ``None`` when it names no place in this book."""
        ...

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        """The characters between the two xpoints, or ``None`` when either names no
        place in this book or the end comes before the start."""
        ...

    def text_of(self, characters: CharacterRange) -> str:
        """The rendered text of the characters, which lie in this book: one newline
        between blocks."""
        ...

    def placement_of(self, characters: CharacterRange) -> Placement:
        """Where the characters lie, leaving out blank text at either end that no xpoint
        names.

        Raises:
            UnplaceableTextError: If no xpoint can name their start or their end.
        """
        ...

    def target_of(self, href: str) -> Caret | None:
        """Where a link leads, such as a table-of-contents entry: the start of an
        element. ``href`` is a spine document's path in the EPUB container,
        percent-encoded, with an optional fragment. A fragment that the spine document
        lacks, or that names an element no xpoint can name, leads to the spine
        document's start. ``None`` when the href names no spine document, or the
        spine document's start has no xpoint either."""
        ...


class BookOpener[B: OpenedBook](Protocol):
    """Opens a book's EPUB."""

    def open(self, epub_content: bytes) -> B:
        """Raises UnreadableEpubError when the EPUB cannot be read."""
        ...


class VersionedBookOpener(BookOpener[OpenedBook], Protocol):
    @property
    def offsets_version(self) -> int:
        """The counting rule this opener counts by. A new version can move any offset."""
        ...
