"""Page Views for the Reading Session tests, one paragraph of the book to a page."""

from datetime import datetime

from src.domain.common.value_objects import (
    CharacterOffset,
    CharacterRange,
    Placement,
    XPoint,
    XPointRange,
)
from src.domain.reading.value_objects.page_view import PageView


def paragraph(number: int) -> XPoint:
    """The start of paragraph ``number``, from 1, in a book's first file; ``minimal.epub`` has four."""
    return XPoint.parse(f"/body/DocFragment[1]/body/div/p[{number}]/text().0")


def offset_of(number: int) -> CharacterOffset:
    """An invented offset for paragraph ``number``: every paragraph is 100 characters."""
    return CharacterOffset(number * 100)


def build_page_view(
    page: int, shown_at: datetime, seconds: float = 60, offsets: CharacterRange | None = None
) -> PageView:
    """The Page View from paragraph ``page`` to the next.

    Pass ``offsets`` when they must be the book's own rather than invented.
    """
    return PageView(
        placement=Placement(
            xpoints=XPointRange(paragraph(page), paragraph(page + 1)),
            offsets=offsets or CharacterRange(offset_of(page), offset_of(page + 1)),
        ),
        shown_at=shown_at,
        duration_ms=round(seconds * 1000),
    )
