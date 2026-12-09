"""Use case for naming a highlight colour, and for taking the name off again."""

from src.application.common.ownership import require_book
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.reading.protocols.highlight_label_repository import (
    HighlightLabelRepositoryProtocol,
)
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.value_objects.highlight_label import HighlightLabel, LabelableColor


class EditHighlightLabelUseCase:
    """Set or clear a colour's label in one book, or globally when no book is given."""

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        highlight_label_repository: HighlightLabelRepositoryProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.highlight_label_repository = highlight_label_repository

    async def set_label(
        self, user_id: int, color: LabelableColor, label: str, book_id: int | None = None
    ) -> HighlightLabel:
        """Store the label, replacing the one the colour had in that scope.

        Raises:
            BookNotFoundError: If a book is given and the user has no such book.
        """
        user, book = await self._scope(user_id, book_id)
        return await self.highlight_label_repository.set_label(user, book, color, label)

    async def clear_label(
        self, user_id: int, color: LabelableColor, book_id: int | None = None
    ) -> None:
        """Delete the label, so a book's colour falls back to the global label.

        A colour with no label in that scope is left as it is.

        Raises:
            BookNotFoundError: If a book is given and the user has no such book.
        """
        user, book = await self._scope(user_id, book_id)
        await self.highlight_label_repository.clear_label(user, book, color)

    async def _scope(self, user_id: int, book_id: int | None) -> tuple[UserId, BookId | None]:
        """The reader and the book the label is scoped to, once the book is known to be theirs."""
        user = UserId(user_id)
        if book_id is None:
            return user, None
        book = BookId(book_id)
        await require_book(self.book_repository, book, user)
        return user, book
