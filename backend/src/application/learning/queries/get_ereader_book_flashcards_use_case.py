"""Read use case for the flashcards a device caches for session-start review."""

from dataclasses import dataclass
from datetime import datetime

from src.application.common.ownership import require_book_by_client_id
from src.application.learning.protocols.review_scheduler import ReviewScheduler
from src.application.learning.queries.due_flashcards import (
    DueFlashcardQueryProtocol,
    DueFlashcardView,
)
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.domain.common.value_objects.ids import UserId


@dataclass(frozen=True)
class EreaderFlashcardsView:
    """A book's active flashcards with previews, and whether its session start reviews them."""

    review_at_session_start: bool
    fetched_at: datetime
    flashcards: tuple[DueFlashcardView, ...]


class GetEreaderBookFlashcardsUseCase:
    def __init__(
        self,
        due_flashcard_query: DueFlashcardQueryProtocol,
        book_repository: BookRepositoryProtocol,
        review_scheduler: ReviewScheduler,
    ) -> None:
        self.due_flashcard_query = due_flashcard_query
        self.book_repository = book_repository
        self.review_scheduler = review_scheduler

    async def get_flashcards(
        self, client_book_id: str, user_id: UserId, now: datetime
    ) -> EreaderFlashcardsView:
        """Every active flashcard of the book, with the previews of a rating given at ``now``.

        Raises:
            BookNotFoundError: If no book matches client_book_id for the user.
        """
        book = await require_book_by_client_id(self.book_repository, client_book_id, user_id)
        cards = await self.due_flashcard_query.list_active_in_book(user_id, book.id, now)
        return EreaderFlashcardsView(
            review_at_session_start=book.review_at_session_start,
            fetched_at=now,
            flashcards=tuple(
                DueFlashcardView(
                    flashcard=card, previews=self.review_scheduler.preview(card.review_state, now)
                )
                for card in cards
            ),
        )
