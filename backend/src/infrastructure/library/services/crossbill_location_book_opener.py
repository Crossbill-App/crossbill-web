"""Character Offsets of a book's EPUB, from the crossbill-location library.

The library's types stop here: the application layer sees only the port's
``OpenedBook``. The module-level functions are this module's public surface for
other adapters that read the same parsed ``Book``.
"""

from collections.abc import Sequence

from crossbill_location import (
    Book,
    EpubError,
    Offset,
    ParseError,
    Point,
    Span,
    UnformattableError,
    UnresolvedError,
)
from crossbill_location import href as link
from crossbill_location.xpoint import (
    XPointer,
    XPointerRange,
    format_element,
    format_range,
    resolve,
    resolve_range,
)

from src.domain.common.value_objects import (
    Caret,
    CharacterOffset,
    CharacterRange,
    Placement,
    XPoint,
    XPointRange,
)
from src.domain.library.exceptions import UnplaceableTextError, UnreadableEpubError
from src.infrastructure.common.memory import trims_memory


def _xpointer(xpoint: XPoint) -> XPointer:
    return XPointer.parse(xpoint.to_string())


def _xpointer_range(xpoints: XPointRange) -> XPointerRange:
    return XPointerRange(_xpointer(xpoints.start), _xpointer(xpoints.end))


def parse_book(epub_content: bytes) -> Book:
    """Parse every document of the EPUB.

    Raises:
        UnreadableEpubError: If the EPUB cannot be read.
    """
    try:
        return Book.from_bytes(epub_content)
    except EpubError as exc:
        raise UnreadableEpubError(str(exc)) from exc


def point_of(book: Book, xpoint: XPoint) -> Point | None:
    """The place the xpoint names, or ``None`` when it names no place in the book.
    Every resolve counts as exact, however closely it matched."""
    try:
        return resolve(book, _xpointer(xpoint)).value
    except (ParseError, UnresolvedError):
        return None


def span_of(book: Book, xpoints: XPointRange) -> Span:
    """The text between the two xpoints. Every resolve counts as exact, however closely
    it matched.

    Raises:
        ParseError: If either xpoint is malformed.
        UnresolvedError: If either names no place in the book, or the end comes
            before the start.
    """
    return resolve_range(book, _xpointer_range(xpoints)).value


def characters_of(span: Span) -> CharacterRange:
    return CharacterRange(CharacterOffset(span.start.offset), CharacterOffset(span.end.offset))


class CrossbillLocationOpenedBook:
    """One opened book."""

    def __init__(self, book: Book) -> None:
        self._book = book

    @property
    def total_characters(self) -> CharacterOffset:
        return CharacterOffset(self._book.length)

    @property
    def block_edges(self) -> Sequence[CharacterOffset]:
        return [CharacterOffset(edge) for edge in self._book.block_edges]

    @property
    def document_edges(self) -> Sequence[CharacterOffset]:
        return [CharacterOffset(edge) for edge in self._book.document_edges]

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        point = point_of(self._book, xpoint)
        return None if point is None else CharacterOffset(point.offset)

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        try:
            span = span_of(self._book, xpoints)
        except (ParseError, UnresolvedError):
            return None
        return characters_of(span)

    def text_of(self, characters: CharacterRange) -> str:
        start = self._book.point_at(Offset(characters.start.value))
        end = self._book.point_at(Offset(characters.end.value))
        return Span(start, end).text()

    def placement_of(self, characters: CharacterRange) -> Placement:
        start, end = characters.start.value, characters.end.value
        try:
            written = format_range(self._book.span_at(Offset(start), Offset(end)))
        except UnformattableError as exc:
            raise UnplaceableTextError(start, end, str(exc)) from exc
        xpoints = XPointRange.parse(str(written.start), str(written.end))
        placed = characters_of(span_of(self._book, xpoints))
        if self.text_of(placed).strip() != self.text_of(characters).strip():
            raise UnplaceableTextError(start, end, "no xpoint names the text at one end")
        return Placement(xpoints, placed)

    def target_of(self, href: str) -> Caret | None:
        # The element a fragment names, or else the start of its document when an
        # xpoint cannot name that element.
        for candidate in dict.fromkeys((href, href.partition("#")[0])):
            try:
                point = link.resolve(self._book, candidate).value
                written = format_element(point)
            except UnresolvedError:
                return None
            except UnformattableError:
                continue
            return Caret(XPoint.parse(str(written)), CharacterOffset(point.offset))
        return None


class CrossbillLocationBookOpener:
    # The crossbill-location major version: only a major release can move an offset.
    # Bumping it makes the app recompute every book's offsets after it starts.
    offsets_version = 1

    @trims_memory
    def open(self, epub_content: bytes) -> CrossbillLocationOpenedBook:
        return CrossbillLocationOpenedBook(parse_book(epub_content))
