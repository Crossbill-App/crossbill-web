"""Character Offsets: places in a book counted in characters of its rendered text."""

from dataclasses import dataclass

from src.domain.common.exceptions import DomainError
from src.domain.common.value_object import ValueObject


@dataclass(frozen=True, order=True)
class CharacterOffset(ValueObject):
    """The number of characters of rendered text from the start of the book to a place in it."""

    value: int

    def __post_init__(self) -> None:
        if self.value < 0:
            raise ValueError("CharacterOffset must be non-negative")


@dataclass(frozen=True)
class CharacterRange(ValueObject):
    """The characters ``[start, end)`` of a book."""

    start: CharacterOffset
    end: CharacterOffset

    def __post_init__(self) -> None:
        if self.end < self.start:
            raise DomainError("A character range cannot end before it starts")

    @property
    def length(self) -> int:
        return self.end.value - self.start.value

    def contains(self, offset: CharacterOffset) -> bool:
        return self.start <= offset < self.end

    def overlap_length(self, other: "CharacterRange") -> int:
        """The number of characters the two ranges share."""
        return max(0, min(self.end, other.end).value - max(self.start, other.start).value)

    def overlaps(self, other: "CharacterRange") -> bool:
        return self.overlap_length(other) > 0
