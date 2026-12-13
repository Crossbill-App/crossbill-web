"""Read use case for one highlight."""

from src.application.common.queries.highlight_row import HighlightRow
from src.application.reading.queries.highlight import HighlightQueryProtocol
from src.domain.common.value_objects.ids import HighlightId, UserId
from src.domain.reading.exceptions import HighlightNotFoundError


class GetHighlightUseCase:
    """Serve one highlight with its tags, flashcards and label."""

    def __init__(self, highlight_query: HighlightQueryProtocol) -> None:
        self.highlight_query = highlight_query

    async def get_highlight(self, highlight_id: int, user_id: int) -> HighlightRow:
        """
        Raises:
            HighlightNotFoundError: If the user has no such highlight.
        """
        highlight = await self.highlight_query.get_highlight(
            HighlightId(highlight_id), UserId(user_id)
        )
        if highlight is None:
            raise HighlightNotFoundError(highlight_id)
        return highlight
