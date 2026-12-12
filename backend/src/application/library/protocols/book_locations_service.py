"""Port for the position questions asked of a book's EPUB: xpoints and Character Offsets."""

from dataclasses import dataclass
from typing import Protocol

from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange


@dataclass(frozen=True)
class LinkTarget:
    """Where a link into the book leads, such as a table-of-contents entry: the start
    of an element, in both of the book's coordinates."""

    xpoint: XPoint
    offset: CharacterOffset


class BookLocations(Protocol):
    """One opened book. Each method answers for one item and is synchronous CPU work."""

    @property
    def length(self) -> CharacterOffset: ...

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

    def target_of(self, href: str) -> LinkTarget | None:
        """Where a link leads: ``href`` is a document's path in the EPUB container,
        percent-encoded, with an optional fragment. A fragment that the document lacks,
        or that names an element no xpoint can name, leads to the document's start.
        ``None`` when the href names no document of the reading order, or the
        document's start has no xpoint either."""
        ...


class BookLocationsOpener[B: BookLocations](Protocol):
    """Opens a book's EPUB as the locations it answers with."""

    def open(self, epub_content: bytes) -> B:
        """Raises UnreadableEpubError when the EPUB cannot be read."""
        ...


class BookLocationsServiceProtocol(BookLocationsOpener[BookLocations], Protocol):
    @property
    def rule_version(self) -> int:
        """The counting rule this service counts by. A new version can move any offset."""
        ...
