"""Port for the position questions asked of a book's EPUB: Character Offsets, and
conversion between stored xpointers and the Web Reader's Readium Locators."""

from typing import Protocol

from src.application.library.locations import Caret, LinkTarget, Locator, Placement
from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange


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

    def locator_of(self, xpoints: XPointRange) -> Locator | None:
        """The Locator quoting the range, or ``None`` when the range names no place in
        this book or one Locator cannot name it (its ends lie in two documents)."""
        ...

    def caret_locator_of(self, xpoint: XPoint) -> Locator | None:
        """A Locator with an empty quote at the xpoint, or ``None`` when the xpoint names
        no place in this book."""
        ...

    def caret_at(self, xpoint: XPoint) -> Caret | None:
        """The xpoint's offset and caret Locator from one resolve, or ``None`` when the
        xpoint names no place in this book."""
        ...

    def text_of(self, characters: CharacterRange) -> str:
        """The rendered text of the characters, which lie in this book: one newline
        between blocks."""
        ...

    def place(self, locator: Locator) -> Placement:
        """Where a Locator lands: found by its quote, or by its progression when it has
        no text. ``cssSelector`` and ``fragments`` are ignored.

        Graded, not filtered: a caller checks ``confidence`` against a floor of its own.

        Raises:
            LocatorNotFoundError: If this book does not hold the place the Locator
                names, or the place holds no text an xpointer can name.
        """
        ...

    def target_of(self, href: str) -> LinkTarget | None:
        """Where a link leads: ``href`` is a document's path in the EPUB container, as
        a Locator's is, with an optional fragment. A fragment that the document lacks,
        or that names an element no xpoint can name, leads to the document's start.
        ``None`` when the href names no document of the reading order, or the
        document's start has no xpoint either."""
        ...


class BookLocationsServiceProtocol(Protocol):
    @property
    def rule_version(self) -> int:
        """The counting rule this service counts by. A new version can move any offset."""
        ...

    def open(self, epub_content: bytes) -> BookLocations:
        """Raises UnreadableEpubError when the EPUB cannot be read."""
        ...
