"""Placement: where in a book something a reader sent lies."""

from dataclasses import dataclass

from src.domain.common.value_objects import CharacterRange, XPointRange


@dataclass(frozen=True)
class Placement:
    """A span of the book in both of its coordinates: xpoints and Character Offsets."""

    xpoints: XPointRange
    offsets: CharacterRange
