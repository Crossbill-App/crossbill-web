"""Read model for one highlight, as a tag change answers with it."""

from typing import Protocol

from src.application.common.queries.highlight_row import HighlightRow
from src.domain.common.value_objects.ids import HighlightId, UserId


class HighlightQueryProtocol(Protocol):
    """Port for reading one highlight with its tags, flashcards and label."""

    async def get_highlight(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightRow | None:
        """The user's highlight as stored, or ``None`` if they have no such highlight."""
        ...
