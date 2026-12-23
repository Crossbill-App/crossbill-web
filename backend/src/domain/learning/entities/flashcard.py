"""
Flashcard entity for spaced repetition learning.
"""

from dataclasses import dataclass, field
from datetime import datetime

from src.domain.common.entity import Entity
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import (
    BookId,
    ChapterId,
    FlashcardId,
    HighlightId,
    NoteId,
    UserId,
)
from src.domain.learning.exceptions import FlashcardSuspendedError
from src.domain.learning.value_objects.flashcard_origin import FlashcardOrigin
from src.domain.learning.value_objects.flashcard_review import FlashcardReview, ReviewArrival
from src.domain.learning.value_objects.flashcard_schedule import FlashcardSchedule
from src.domain.learning.value_objects.flashcard_status import FlashcardStatus


@dataclass
class Flashcard(Entity[FlashcardId]):
    """
    A question and answer reviewed by spaced repetition.

    Business Rules:
    - Question and answer cannot be empty
    - Flashcard can optionally be linked to a highlight, chapter, or note
    - Flashcard must be associated with a book
    - A suspended flashcard takes no reviews
    - Its schedule is derived from its Flashcard Reviews, at most one per instant
    """

    id: FlashcardId
    user_id: UserId
    book_id: BookId
    question: str
    answer: str
    highlight_id: HighlightId | None = None
    chapter_id: ChapterId | None = None
    note_id: NoteId | None = None
    origin: FlashcardOrigin = FlashcardOrigin.MANUAL
    status: FlashcardStatus = FlashcardStatus.ACTIVE
    schedule: FlashcardSchedule | None = None

    _reviews: list[FlashcardReview] = field(default_factory=list, repr=False)
    _pending_review: FlashcardReview | None = field(default=None, repr=False)

    def __post_init__(self) -> None:
        """Validate invariants."""
        if not self.question or not self.question.strip():
            raise DomainError("Question cannot be empty")
        if not self.answer or not self.answer.strip():
            raise DomainError("Answer cannot be empty")

    def update_question(self, question: str) -> None:
        """
        Update the question.

        Args:
            question: New question text

        Raises:
            DomainError: If question is empty
        """
        if not question or not question.strip():
            raise DomainError("Question cannot be empty")
        self.question = question.strip()

    def update_answer(self, answer: str) -> None:
        """
        Update the answer.

        Args:
            answer: New answer text

        Raises:
            DomainError: If answer is empty
        """
        if not answer or not answer.strip():
            raise DomainError("Answer cannot be empty")
        self.answer = answer.strip()

    @property
    def reviews(self) -> tuple[FlashcardReview, ...]:
        """Every review the flashcard has: the stored ones in time order, then any just recorded."""
        return tuple(self._reviews)

    @property
    def pending_review(self) -> FlashcardReview | None:
        """The review recorded since the flashcard was loaded, for the repository to insert."""
        return self._pending_review

    def record_review(self, review: FlashcardReview) -> ReviewArrival:
        """Add a review to the flashcard's log, saying how its schedule must follow.

        A review the flashcard already holds is a duplicate even once the flashcard is suspended.

        Raises:
            FlashcardSuspendedError: If the flashcard is suspended and the review is new.
        """
        if self._has_review_at(review.reviewed_at):
            return ReviewArrival.DUPLICATE
        if self.status is FlashcardStatus.SUSPENDED:
            raise FlashcardSuspendedError(self.id.value)
        arrival = (
            ReviewArrival.IN_ORDER if self._follows_last_review(review) else ReviewArrival.LATE
        )
        self._reviews.append(review)
        self._pending_review = review
        return arrival

    def apply_schedule(self, schedule: FlashcardSchedule) -> None:
        """Take the schedule the flashcard's reviews add up to."""
        self.schedule = schedule

    def set_status(self, status: FlashcardStatus) -> None:
        """Suspend or unsuspend the flashcard, keeping its schedule as it is."""
        self.status = status

    def _has_review_at(self, moment: datetime) -> bool:
        return any(review.reviewed_at == moment for review in self._reviews)

    def _follows_last_review(self, review: FlashcardReview) -> bool:
        return self.schedule is None or review.reviewed_at > self.schedule.last_review

    @classmethod
    def create(
        cls,
        *,
        user_id: UserId,
        book_id: BookId,
        question: str,
        answer: str,
        origin: FlashcardOrigin,
        highlight_id: HighlightId | None = None,
        chapter_id: ChapterId | None = None,
        note_id: NoteId | None = None,
    ) -> "Flashcard":
        """Create a new flashcard (ID will be 0 until persisted)."""
        return cls(
            id=FlashcardId.generate(),
            user_id=user_id,
            book_id=book_id,
            question=question.strip(),
            answer=answer.strip(),
            highlight_id=highlight_id,
            chapter_id=chapter_id,
            note_id=note_id,
            origin=origin,
        )

    @classmethod
    def create_with_id(
        cls,
        *,
        id: FlashcardId,
        user_id: UserId,
        book_id: BookId,
        question: str,
        answer: str,
        created_at: datetime,
        updated_at: datetime,
        highlight_id: HighlightId | None = None,
        chapter_id: ChapterId | None = None,
        note_id: NoteId | None = None,
        origin: FlashcardOrigin = FlashcardOrigin.MANUAL,
        status: FlashcardStatus = FlashcardStatus.ACTIVE,
        schedule: FlashcardSchedule | None = None,
        reviews: tuple[FlashcardReview, ...] = (),
    ) -> "Flashcard":
        """Reconstitute a flashcard from persistence."""
        return cls(
            id=id,
            user_id=user_id,
            book_id=book_id,
            question=question,
            answer=answer,
            highlight_id=highlight_id,
            chapter_id=chapter_id,
            note_id=note_id,
            origin=origin,
            status=status,
            schedule=schedule,
            _reviews=list(reviews),
        )
