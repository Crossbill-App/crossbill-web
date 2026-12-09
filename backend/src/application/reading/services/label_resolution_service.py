"""Application service that resolves highlight labels for a book.

Every read model that renders highlights depends on this one service, so the
rule -- a book's label for a colour, else the global one -- lives in one place.
"""

from src.application.reading.protocols.highlight_label_repository import (
    HighlightLabelRepositoryProtocol,
)
from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.value_objects.highlight_label import effective_labels


class LabelResolutionService:
    """Resolves the label each colour wears in one of a reader's books."""

    def __init__(self, highlight_label_repository: HighlightLabelRepositoryProtocol) -> None:
        self._label_repository = highlight_label_repository

    async def resolve_for_book(self, user_id: UserId, book_id: BookId) -> dict[str, str]:
        """Map each labelled colour to the label a highlight of that colour shows in the book."""
        return effective_labels(await self._label_repository.find_for_book(user_id, book_id))
