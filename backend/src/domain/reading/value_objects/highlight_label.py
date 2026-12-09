"""Highlight labels: the names a reader gives the colours highlights are drawn in.

A highlight's label is its book's label for its colour, else the reader's global
label for that colour.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import Final

from src.domain.common.value_objects.ids import BookId


class LabelableColor(StrEnum):
    """The nine KOReader colours: the only ones that take a label or an in-app recolouring.

    A sync stores whatever colour an e-reader sends; one outside this set shows in
    the neutral colour and stays unlabelled until it joins the set. Listed in the
    order the app offers them.
    """

    YELLOW = "yellow"
    ORANGE = "orange"
    RED = "red"
    PURPLE = "purple"
    BLUE = "blue"
    CYAN = "cyan"
    GREEN = "green"
    OLIVE = "olive"
    GRAY = "gray"


DISPLAY_COLORS: Final[dict[str, str]] = {
    LabelableColor.YELLOW: "#F59E0B",
    LabelableColor.ORANGE: "#F97316",
    LabelableColor.RED: "#EF4444",
    LabelableColor.PURPLE: "#8B5CF6",
    LabelableColor.BLUE: "#3B82F6",
    LabelableColor.CYAN: "#06B6D4",
    LabelableColor.GREEN: "#10B981",
    LabelableColor.OLIVE: "#84CC16",
    LabelableColor.GRAY: "#6B7280",
}

NEUTRAL_DISPLAY_COLOR: Final = "#6B7280"


def display_color_for(color: str) -> str:
    """The hex colour the app draws an e-reader colour in, neutral for one it does not know."""
    return DISPLAY_COLORS.get(color, NEUTRAL_DISPLAY_COLOR)


@dataclass(frozen=True)
class HighlightLabel:
    """The name a reader gave one colour, in one book or -- with no book -- everywhere."""

    book_id: BookId | None
    color: str
    label: str


def effective_labels(labels: Iterable[HighlightLabel]) -> dict[str, str]:
    """Map each colour to the label it wears in a book, given that book's and the global labels."""
    scoped = sorted(labels, key=lambda label: label.book_id is not None)
    return {label.color: label.label for label in scoped}
