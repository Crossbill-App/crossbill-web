"""Character Offsets and Readium Locators, from the crossbill-location library.

The library's types stop here: the application layer sees only the port's
``BookLocations`` and ``src.application.library.locations``.
"""

import structlog
from crossbill_location import (
    Book,
    Confidence,
    EpubError,
    Offset,
    ParseError,
    Point,
    Span,
    UnformattableError,
    UnresolvedError,
    readium,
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

from src.application.library.locations import (
    Caret,
    LinkTarget,
    Locator,
    LocatorLocations,
    LocatorNotFoundError,
    LocatorText,
    Placement,
    PlacementConfidence,
)
from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint, XPointRange
from src.domain.library.exceptions import UnreadableEpubError
from src.infrastructure.common.memory import trims_memory

logger = structlog.get_logger(__name__)

# What the library raises for an xpointer or a Locator that names no place it can
# resolve or write: one position lost, never the book.
_UNPLACEABLE = (ParseError, UnresolvedError, UnformattableError)

_CONFIDENCE = {
    Confidence.EXACT: PlacementConfidence.EXACT,
    Confidence.AMBIGUOUS: PlacementConfidence.AMBIGUOUS,
    Confidence.APPROXIMATE: PlacementConfidence.APPROXIMATE,
}


def _xpointer(xpoint: XPoint) -> XPointer:
    return XPointer.parse(xpoint.to_string())


def _xpointer_range(xpoints: XPointRange) -> XPointerRange:
    return XPointerRange(_xpointer(xpoints.start), _xpointer(xpoints.end))


def _to_locator(locator: readium.Locator) -> Locator:
    if locator.type is None:
        raise ValueError(f"crossbill-location wrote a Locator without a type: {locator.href}")
    return Locator(
        href=locator.href,
        type=locator.type,
        locations=LocatorLocations(
            progression=locator.locations.progression,
            css_selector=locator.locations.css_selector,
        ),
        text=LocatorText(
            before=locator.text.before,
            highlight=locator.text.highlight,
            after=locator.text.after,
        ),
    )


def _to_library_locator(locator: Locator) -> readium.Locator:
    """Only what the library resolves by: the quote, or else the progression."""
    return readium.Locator(
        href=locator.href,
        type=locator.type,
        locations=readium.Locations(progression=locator.locations.progression),
        text=readium.Text(
            before=locator.text.before,
            highlight=locator.text.highlight,
            after=locator.text.after,
        ),
    )


class _LibraryBookLocations:
    """One parsed book. Every xpointer resolve counts as exact, however closely it matched."""

    def __init__(self, book: Book) -> None:
        self._book = book

    @property
    def length(self) -> CharacterOffset:
        return CharacterOffset(self._book.length)

    def _point(self, xpoint: XPoint) -> Point:
        return resolve(self._book, _xpointer(xpoint)).value

    def _span(self, xpoints: XPointRange) -> Span:
        return resolve_range(self._book, _xpointer_range(xpoints)).value

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        try:
            point = self._point(xpoint)
        except (ParseError, UnresolvedError):
            return None
        return CharacterOffset(point.offset)

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        try:
            span = self._span(xpoints)
        except (ParseError, UnresolvedError):
            return None
        return CharacterRange(CharacterOffset(span.start.offset), CharacterOffset(span.end.offset))

    def locator_of(self, xpoints: XPointRange) -> Locator | None:
        try:
            span = self._span(xpoints)
            return _to_locator(readium.format_range(span))
        except _UNPLACEABLE as exc:
            logger.info(
                "underivable_locator",
                start_xpoint=xpoints.start.to_string(),
                end_xpoint=xpoints.end.to_string(),
                reason=str(exc),
            )
            return None

    def caret_locator_of(self, xpoint: XPoint) -> Locator | None:
        try:
            point = self._point(xpoint)
            return _to_locator(readium.format(point))
        except _UNPLACEABLE as exc:
            logger.info("underivable_locator", xpoint=xpoint.to_string(), reason=str(exc))
            return None

    def caret_at(self, xpoint: XPoint) -> Caret | None:
        try:
            point = self._point(xpoint)
        except (ParseError, UnresolvedError):
            return None
        try:
            locator = _to_locator(readium.format(point))
        except _UNPLACEABLE as exc:
            logger.info("underivable_locator", xpoint=xpoint.to_string(), reason=str(exc))
            locator = None
        return Caret(CharacterOffset(point.offset), locator)

    def text_of(self, characters: CharacterRange) -> str:
        start = self._book.point_at(Offset(characters.start.value))
        end = self._book.point_at(Offset(characters.end.value))
        return Span(start, end).text()

    def place(self, locator: Locator) -> Placement:
        try:
            found = readium.resolve_range(self._book, _to_library_locator(locator))
            span = found.value
            xpointers = format_range(span)
        except _UNPLACEABLE as exc:
            raise LocatorNotFoundError(f"Cannot place locator {locator.href!r}: {exc}") from exc
        return Placement(
            xpoints=XPointRange.parse(str(xpointers.start), str(xpointers.end)),
            offsets=CharacterRange(
                CharacterOffset(span.start.offset), CharacterOffset(span.end.offset)
            ),
            confidence=_CONFIDENCE[found.confidence],
        )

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
    def open(self, epub_content: bytes) -> _LibraryBookLocations:
        try:
            return _LibraryBookLocations(Book.from_bytes(epub_content))
        except EpubError as exc:
            raise UnreadableEpubError(str(exc)) from exc
