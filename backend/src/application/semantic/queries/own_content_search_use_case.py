"""Read use case for the assistant's search of the user's Own Content."""

from collections.abc import Mapping

from src.application.library.queries.book_list import BookListQueryProtocol
from src.application.semantic.content_type import ContentType
from src.application.semantic.queries.ranked_content import (
    RankedContentGroupsView,
)
from src.application.semantic.queries.ranked_search import RankedSearch
from src.domain.common.value_objects.ids import UserId

OWN_CONTENT_LIMITS: Mapping[ContentType, int] = {
    ContentType.HIGHLIGHT: 15,
    ContentType.NOTE: 10,
    ContentType.DIGEST: 5,
}


class UnknownBooksError(Exception):
    """Raised when a search is scoped to ids that are not the user's Books."""

    def __init__(self, book_ids: frozenset[int]) -> None:
        super().__init__(f"Not the user's books: {sorted(book_ids)}")
        self.book_ids = book_ids


class OwnContentSearchUseCase:
    def __init__(
        self,
        ranked_search: RankedSearch,
        books: BookListQueryProtocol,
    ) -> None:
        self.ranked_search = ranked_search
        self.books = books

    async def execute(
        self, *, query_text: str, user_id: UserId, book_ids: frozenset[int] | None
    ) -> RankedContentGroupsView:
        """The user's content closest to the query, in the given Books or in the whole library.

        Raises:
            UnknownBooksError: If any of the ids is not one of the user's Books
            EmbeddingClientError: If the query cannot be embedded
        """
        if book_ids is not None and (unknown := book_ids - await self.books.list_ids(user_id)):
            raise UnknownBooksError(unknown)
        return await self.ranked_search.search(
            query_text=query_text,
            user_id=user_id.value,
            book_ids=book_ids,
            limits=OWN_CONTENT_LIMITS,
        )
