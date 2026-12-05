"""Places in a book a Reading Session records."""

from dataclasses import dataclass

from src.domain.common.value_objects import CharacterOffset, XPoint


@dataclass(frozen=True)
class ReadingPlace:
    """Where a reader is: the xpoint and the Character Offset the book places it at."""

    xpoint: XPoint
    offset: CharacterOffset
