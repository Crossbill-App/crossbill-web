"""Read use case for where a book's highlights are, as Readium Locators."""

from src.application.web_reader.queries.highlight_locators import (
    HighlightLocatorQueryProtocol,
    HighlightLocators,
    HighlightLocatorView,
)
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.exceptions import BookNotFoundError


class GetBookHighlightLocatorsUseCase:
    """Answer where every live highlight of one book is."""

    def __init__(
        self,
        highlight_locator_query: HighlightLocatorQueryProtocol,
        highlight_locators: HighlightLocators,
    ) -> None:
        self.highlight_locator_query = highlight_locator_query
        self.highlight_locators = highlight_locators

    async def get_book_highlight_locators(
        self, book_id: BookId, user_id: UserId
    ) -> list[HighlightLocatorView]:
        """Return one entry per live highlight of the book, in highlight-id order.

        Raises:
            BookNotFoundError: If the user has no such book.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        highlights = await self.highlight_locator_query.xpoints_for_book(book_id, user_id)
        if highlights is None:
            raise BookNotFoundError(book_id.value)
        return await self.highlight_locators.derive(highlights)
