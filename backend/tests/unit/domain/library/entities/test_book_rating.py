"""Which values a Book Rating refuses."""

import math

import pytest

from src.domain.common.exceptions import ValidationError
from src.domain.common.value_objects.character_offset import CharacterOffset
from src.domain.common.value_objects.ids import UserId
from src.domain.library.entities.book import Book


@pytest.fixture
def book() -> Book:
    return Book.create(
        user_id=UserId(1),
        title="Emma",
        total_characters=CharacterOffset(1000),
        offsets_version=1,
    )


@pytest.mark.parametrize("rating", [0, -0.5, 5.5, 3.2, math.nan, math.inf])
def test_ratings_off_the_half_step_scale_are_refused(book: Book, rating: float) -> None:
    book.rating = 3
    with pytest.raises(ValidationError):
        book.set_rating(rating)
    assert book.rating == 3
