"""Places in a book a Reading Session records."""

from dataclasses import dataclass

from src.domain.common.value_objects import CharacterOffset, XPoint


@dataclass(frozen=True)
class SessionOffsets:
    """Where a session began and where it stopped. ``end`` can come before ``start``: a
    reader can stop behind where they began."""

    start: CharacterOffset
    end: CharacterOffset

    def contains(self, offset: CharacterOffset) -> bool:
        """Both ends included; a session that ends behind where it began contains nothing."""
        return self.start <= offset <= self.end


@dataclass(frozen=True)
class ReadingPlace:
    """Where a reader is: the xpoint and the Character Offset the book places it at."""

    xpoint: XPoint
    offset: CharacterOffset
