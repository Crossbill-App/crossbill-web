"""Character Offsets of a book's EPUB, from the crossbill-location library.

The library's types stop here: the application layer sees only the port's
``BookLocations``.
"""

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
    resolve,
    resolve_range,
)

from src.application.library.protocols.book_locations_service import LinkTarget
from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange
from src.domain.library.exceptions import UnreadableEpubError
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


class CrossbillLocationBookLocations:
    """One parsed book. Every xpointer resolve counts as exact, however closely it matched."""

    def __init__(self, book: Book) -> None:
        self._book = book

    @property
    def length(self) -> CharacterOffset:
        return CharacterOffset(self._book.length)

    def _point(self, xpoint: XPoint) -> Point | None:
        try:
            return resolve(self._book, _xpointer(xpoint)).value
        except (ParseError, UnresolvedError):
            return None

    def _span(self, xpoints: XPointRange) -> Span:
        return resolve_range(self._book, _xpointer_range(xpoints)).value

    @staticmethod
    def _characters(span: Span) -> CharacterRange:
        return CharacterRange(CharacterOffset(span.start.offset), CharacterOffset(span.end.offset))

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        point = self._point(xpoint)
        return None if point is None else CharacterOffset(point.offset)

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        try:
            span = self._span(xpoints)
        except (ParseError, UnresolvedError):
            return None
        return self._characters(span)

    def text_of(self, characters: CharacterRange) -> str:
        start = self._book.point_at(Offset(characters.start.value))
        end = self._book.point_at(Offset(characters.end.value))
        return Span(start, end).text()

    def target_of(self, href: str) -> LinkTarget | None:
        # The element a fragment names, or else the start of its document when an
        # xpointer cannot name that element.
        for candidate in dict.fromkeys((href, href.partition("#")[0])):
            try:
                point = link.resolve(self._book, candidate).value
                written = format_element(point)
            except UnresolvedError:
                return None
            except UnformattableError:
                continue
            return LinkTarget(XPoint.parse(str(written)), CharacterOffset(point.offset))
        return None


class CrossbillLocationBookLocationsService:
    # The crossbill-location major version: only a major release can move an offset.
    # Bumping it makes the app recompute every book's offsets after it starts.
    rule_version = 1

    @trims_memory
    def open(self, epub_content: bytes) -> CrossbillLocationBookLocations:
        return CrossbillLocationBookLocations(parse_book(epub_content))
