"""Protocol for the highlight label repository."""

from typing import Protocol

from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.value_objects.highlight_label import HighlightLabel, LabelableColor


class HighlightLabelRepositoryProtocol(Protocol):
    """Interface for highlight label persistence.

    A ``book_id`` of ``None`` names the reader's global scope.
    """

    async def find_for_book(self, user_id: UserId, book_id: BookId) -> list[HighlightLabel]:
        """Return the book's own labels together with the reader's global ones."""
        ...

    async def set_label(
        self, user_id: UserId, book_id: BookId | None, color: LabelableColor, label: str
    ) -> HighlightLabel:
        """Name a colour in one scope, replacing the name it had there."""
        ...

    async def clear_label(
        self, user_id: UserId, book_id: BookId | None, color: LabelableColor
    ) -> None:
        """Remove a colour's name from one scope; no error when it has none."""
        ...
