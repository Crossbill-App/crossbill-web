"""FlashcardSchedule value object."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


class ReviewPhase(StrEnum):
    """The FSRS state a reviewed flashcard is in."""

    LEARNING = "learning"
    REVIEW = "review"
    RELEARNING = "relearning"


@dataclass(frozen=True)
class FlashcardSchedule:
    """The schedule a flashcard's reviews add up to; a flashcard with no reviews has none."""

    phase: ReviewPhase
    step: int | None
    stability: float
    difficulty: float
    due: datetime
    last_review: datetime

    def retrievability_key(self, now: datetime) -> float:
        """Seconds since the last review per unit of stability; the larger, the less retrievable."""
        return (now - self.last_review).total_seconds() / self.stability
