"""Caret: a place in a book with no extent."""

from dataclasses import dataclass

from src.domain.common.value_objects import CharacterOffset, XPoint


@dataclass(frozen=True)
class Caret:
    """The point between two characters of the book, as its xpoint and Character Offset."""

    xpoint: XPoint
    offset: CharacterOffset
