"""Character Offsets counted by the crossbill-location library."""

from crossbill_location import Book, EpubError, ParseError, UnresolvedError
from crossbill_location.xpoint import XPointer, XPointerRange, resolve, resolve_range

from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange
from src.domain.library.exceptions import UnreadableEpubError
from src.infrastructure.common.memory import trims_memory


def _xpointer(xpoint: XPoint) -> XPointer:
    return XPointer.parse(xpoint.to_string())


class _LibraryBookOffsets:
    """One parsed book. Every resolve counts as exact, however closely it matched."""

    def __init__(self, book: Book) -> None:
        self._book = book

    @property
    def length(self) -> CharacterOffset:
        return CharacterOffset(self._book.length)

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        try:
            point = resolve(self._book, _xpointer(xpoint)).value
        except (ParseError, UnresolvedError):
            return None
        return CharacterOffset(point.offset)

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        try:
            span = resolve_range(
                self._book, XPointerRange(_xpointer(xpoints.start), _xpointer(xpoints.end))
            ).value
        except (ParseError, UnresolvedError):
            return None
        return CharacterRange(CharacterOffset(span.start.offset), CharacterOffset(span.end.offset))


class CrossbillLocationBookOffsetsService:
    # The crossbill-location major version: only a major release can move an offset.
    # Bumping it makes the app recompute every book's offsets after it starts.
    rule_version = 1

    @trims_memory
    def open(self, epub_content: bytes) -> _LibraryBookOffsets:
        try:
            return _LibraryBookOffsets(Book.from_bytes(epub_content))
        except EpubError as exc:
            raise UnreadableEpubError(str(exc)) from exc
