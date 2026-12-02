"""Where a Reading Session began and where the reader is now, as Character Offsets."""

from dataclasses import dataclass
from typing import Self

from src.domain.common.value_objects import CharacterOffset, XPoint


@dataclass(frozen=True)
class SessionOffsets:
    """``end`` can come before ``start``: a reader can finish a sitting behind where it began."""

    start: CharacterOffset
    end: CharacterOffset

    @classmethod
    def at(cls, offset: CharacterOffset) -> Self:
        """A session that begins at one place and has not moved from it."""
        return cls(start=offset, end=offset)

    def contains(self, offset: CharacterOffset) -> bool:
        """Whether ``offset`` lies between the two ends, both included.

        A session that ends behind where it began contains nothing.
        """
        return self.start <= offset <= self.end


@dataclass(frozen=True)
class ReadingPlace:
    """Where a reader is, with ``offset`` ``None`` when the xpoint names no place in the book."""

    xpoint: XPoint
    offset: CharacterOffset | None
