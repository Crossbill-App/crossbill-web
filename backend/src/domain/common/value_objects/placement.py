"""Placement: where in a book something a reader sent lies."""

from dataclasses import dataclass

from .caret import Caret
from .character_offset import CharacterRange
from .xpoint import XPointRange


@dataclass(frozen=True)
class Placement:
    """A span of the book in both of its coordinates: xpoints and Character Offsets."""

    xpoints: XPointRange
    offsets: CharacterRange

    @property
    def start(self) -> Caret:
        """Where the span starts."""
        return Caret(self.xpoints.start, self.offsets.start)
