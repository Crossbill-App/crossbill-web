"""Read model for the queue of Due Flashcards.

These are view DTOs, not domain entities: they exist to be rendered and must
never be fed back into a command. See ``docs/adr/0001-read-models-and-query-services.md``.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.application.common.queries.refs import FlashcardRef
from src.application.learning.protocols.review_scheduler import ReviewScheduler
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.learning.value_objects.flashcard_review import FlashcardRating
from src.domain.learning.value_objects.flashcard_schedule import FlashcardSchedule


@dataclass(frozen=True)
class FlashcardInContextView(FlashcardRef):
    """A flashcard with its book, chapter and source, as review shows it.

    ``chapter_name`` is the flashcard's own chapter, else its highlight's.
    """

    book_title: str
    chapter_name: str | None
    highlight_text: str | None
    note_title: str | None
    schedule: FlashcardSchedule | None


@dataclass(frozen=True)
class PaginatedFlashcardsInContext:
    """One page of the queue before previews, plus the length of the whole queue."""

    flashcards: tuple[FlashcardInContextView, ...]
    total: int


@dataclass(frozen=True)
class QueuedFlashcardView:
    """A flashcard in a review queue and the due date each rating given now would set."""

    flashcard: FlashcardInContextView
    previews: Mapping[FlashcardRating, datetime]


def with_previews(
    flashcards: Iterable[FlashcardInContextView], scheduler: ReviewScheduler, now: datetime
) -> tuple[QueuedFlashcardView, ...]:
    """Pair each flashcard with the due date each rating given at ``now`` would set."""
    return tuple(
        QueuedFlashcardView(
            flashcard=flashcard, previews=scheduler.preview(flashcard.schedule, now)
        )
        for flashcard in flashcards
    )


@dataclass(frozen=True)
class PaginatedDueFlashcards:
    """One page of the queue, plus the length of the whole queue."""

    flashcards: tuple[QueuedFlashcardView, ...]
    total: int


class DueFlashcardQueryProtocol(Protocol):
    """Port for reading the user's Due Flashcards."""

    async def list_due(
        self, user_id: UserId, now: datetime, book_id: BookId | None, limit: int, offset: int
    ) -> PaginatedFlashcardsInContext:
        """Return a page of the active flashcards due by ``now`` or never reviewed.

        Flashcards whose review time has passed come first, lowest retrievability
        first; then new flashcards one book at a time, in book order with chapterless
        ones last.
        """
        ...

    async def list_active_in_book(
        self, user_id: UserId, book_id: BookId, now: datetime
    ) -> tuple[FlashcardInContextView, ...]:
        """Return every active flashcard of the book as an e-reader caches it for later review.

        Flashcards due by ``now`` come first, lowest retrievability first; then those
        not yet due, soonest first; then new ones in book order.
        """
        ...
