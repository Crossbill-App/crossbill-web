"""A highlight's label: its book's label for its colour, else the global one."""

import pytest

from src.domain.common.value_objects import BookId
from src.domain.reading.value_objects.highlight_label import (
    NEUTRAL_DISPLAY_COLOR,
    HighlightLabel,
    display_color_for,
    effective_labels,
)

BOOK = BookId(7)


def test_a_books_label_wins_over_the_global_one_for_the_same_colour() -> None:
    labels = [
        HighlightLabel(book_id=BOOK, color="yellow", label="Key idea"),
        HighlightLabel(book_id=None, color="yellow", label="Important"),
        HighlightLabel(book_id=None, color="red", label="Disagree"),
    ]

    for ordered in (labels, labels[::-1]):
        assert effective_labels(ordered) == {"yellow": "Key idea", "red": "Disagree"}


@pytest.mark.parametrize(
    ("color", "shown"),
    [
        ("yellow", "#F59E0B"),
        ("gray", "#6B7280"),
        ("magenta", NEUTRAL_DISPLAY_COLOR),
        ("", NEUTRAL_DISPLAY_COLOR),
    ],
)
def test_the_display_colour_comes_from_the_fixed_map_and_is_neutral_otherwise(
    color: str, shown: str
) -> None:
    assert display_color_for(color) == shown
