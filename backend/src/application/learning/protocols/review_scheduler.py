from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Protocol

from src.domain.learning.value_objects.flashcard_review import FlashcardRating, FlashcardReview
from src.domain.learning.value_objects.flashcard_schedule import FlashcardSchedule


class ReviewScheduler(Protocol):
    """Port for the spaced-repetition algorithm that schedules a flashcard from its reviews."""

    def review(
        self, schedule: FlashcardSchedule | None, review: FlashcardReview
    ) -> FlashcardSchedule:
        """The schedule a flashcard on ``schedule`` (``None`` when new) moves to after one more review."""
        ...

    def replay(self, reviews: Sequence[FlashcardReview]) -> FlashcardSchedule:
        """The schedule a new flashcard reaches after all of ``reviews``, taken in time order."""
        ...

    def preview(
        self, schedule: FlashcardSchedule | None, now: datetime
    ) -> Mapping[FlashcardRating, datetime]:
        """The due date each rating given at ``now`` would set, without fuzz."""
        ...
