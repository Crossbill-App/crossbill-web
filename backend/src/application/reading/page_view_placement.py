"""Placing a Page View in a book, shared by every reader that reports them."""

from datetime import datetime

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import CharacterOffset, CharacterRange, XPoint
from src.domain.common.value_objects.position_index import PositionIndex
from src.domain.reading.value_objects.page_view import PageView


def place_page_view(
    position_index: PositionIndex,
    start_xpoint: str,
    end_xpoint: str,
    shown_at: datetime,
    duration_ms: int,
) -> PageView | None:
    """Place a Page View by its xpoints, or ``None`` if they do not resolve or it is malformed."""
    start_offset = position_index.character_offset(start_xpoint)
    end_offset = position_index.character_offset(end_xpoint)
    if start_offset is None or end_offset is None:
        return None
    try:
        return PageView(
            start_xpoint=XPoint.parse(start_xpoint),
            end_xpoint=XPoint.parse(end_xpoint),
            offsets=CharacterRange(CharacterOffset(start_offset), CharacterOffset(end_offset)),
            shown_at=shown_at,
            duration_ms=duration_ms,
        )
    except DomainError:
        return None
