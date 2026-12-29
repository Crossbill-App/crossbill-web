"""Read use case for the books that have Due Flashcards."""

from datetime import datetime

from src.application.learning.queries.due_flashcards import (
    BooksWithDueFlashcards,
    DueFlashcardQueryProtocol,
)
from src.domain.common.value_objects.ids import UserId


class GetBooksWithDueFlashcardsUseCase:
    def __init__(self, due_flashcard_query: DueFlashcardQueryProtocol) -> None:
        self.due_flashcard_query = due_flashcard_query

    async def get_books(self, user_id: int, now: datetime) -> BooksWithDueFlashcards:
        """Return the books with flashcards due at ``now``, the one with most first."""
        return await self.due_flashcard_query.list_books_with_due(UserId(user_id), now)
