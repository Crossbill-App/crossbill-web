"""Readium Locators of a book's EPUB, from the crossbill-location library.

The library's ``Locator`` and ``Confidence`` stop here: the application layer sees
only ``src.application.web_reader.locators``.
"""

import structlog
from crossbill_location import (
    Confidence,
    ParseError,
    UnformattableError,
    UnresolvedError,
    readium,
)
from crossbill_location.xpoint import format_range

from src.application.web_reader.locators import (
    Locator,
    LocatorLocations,
    LocatorNotFoundError,
    LocatorText,
    Placement,
    PlacementConfidence,
)
from src.domain.common.value_objects import XPoint, XPointRange
from src.infrastructure.common.memory import trims_memory
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocations,
    parse_book,
)

logger = structlog.get_logger(__name__)

# What the library raises for an xpointer or a Locator that names no place it can
# resolve or write: one position lost, never the book.
_UNPLACEABLE = (ParseError, UnresolvedError, UnformattableError)

_CONFIDENCE = {
    Confidence.EXACT: PlacementConfidence.EXACT,
    Confidence.AMBIGUOUS: PlacementConfidence.AMBIGUOUS,
    Confidence.APPROXIMATE: PlacementConfidence.APPROXIMATE,
}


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


class CrossbillLocationReadiumBookLocations(CrossbillLocationBookLocations):
    """One parsed book, answering in Locators as well as offsets."""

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
        point = self._point(xpoint)
        if point is None:
            return None
        # A caret lies in one spine document, so the library always writes its Locator.
        return _to_locator(readium.format(point))

    def place(self, locator: Locator) -> Placement:
        try:
            found = readium.resolve_range(self._book, _to_library_locator(locator))
            span = found.value
            xpointers = format_range(span)
        except _UNPLACEABLE as exc:
            raise LocatorNotFoundError(f"Cannot place locator {locator.href!r}: {exc}") from exc
        return Placement(
            xpoints=XPointRange.parse(str(xpointers.start), str(xpointers.end)),
            offsets=self._characters(span),
            confidence=_CONFIDENCE[found.confidence],
        )


class CrossbillLocationReadiumBookLocationsService:
    """Opens a book's EPUB with crossbill-location, for offsets and Locators alike."""

    @trims_memory
    def open(self, epub_content: bytes) -> CrossbillLocationReadiumBookLocations:
        return CrossbillLocationReadiumBookLocations(parse_book(epub_content))
