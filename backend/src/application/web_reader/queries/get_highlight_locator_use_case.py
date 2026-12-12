"""Read use case for where one highlight is, as a Readium Locator."""

from src.application.web_reader.queries.highlight_locators import (
    HighlightLocatorQueryProtocol,
    HighlightLocators,
    HighlightLocatorView,
)
from src.domain.common.value_objects.ids import HighlightId, UserId
from src.domain.reading.exceptions import HighlightNotFoundError


class GetHighlightLocatorUseCase:
    """Answer where one live highlight is."""

    def __init__(
        self,
        highlight_locator_query: HighlightLocatorQueryProtocol,
        highlight_locators: HighlightLocators,
    ) -> None:
        self.highlight_locator_query = highlight_locator_query
        self.highlight_locators = highlight_locators

    async def get_highlight_locator(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightLocatorView:
        """Return where the highlight is.

        Raises:
            HighlightNotFoundError: If the user has no live highlight with that id.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        highlight = await self.highlight_locator_query.xpoints_for_highlight(highlight_id, user_id)
        if highlight is None:
            raise HighlightNotFoundError(highlight_id.value)
        [view] = await self.highlight_locators.derive(highlight)
        return view
