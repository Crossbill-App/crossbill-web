"""Caret: a place in a book with no extent."""

from dataclasses import dataclass

from .character_offset import CharacterOffset
from .xpoint import XPoint


@dataclass(frozen=True)
class Caret:
    """The point between two characters of the book, as its xpoint and Character Offset."""

    xpoint: XPoint
    offset: CharacterOffset
