"""Read use case for the assistant's search of the user's Own Content."""

from collections.abc import Mapping

from src.application.semantic.content_type import ContentType
from src.application.semantic.queries.ranked_content import (
    RankedContentGroupsView,
)
from src.application.semantic.queries.ranked_search import RankedSearch
from src.application.semantic.queries.search_scope import SearchScope

OWN_CONTENT_LIMITS: Mapping[ContentType, int] = {
    ContentType.HIGHLIGHT: 15,
    ContentType.NOTE: 10,
    ContentType.DIGEST: 5,
}


class OwnContentSearchUseCase:
    def __init__(self, ranked_search: RankedSearch) -> None:
        self.ranked_search = ranked_search

    async def execute(self, *, query_text: str, scope: SearchScope) -> RankedContentGroupsView:
        """The user's content in the scope that is closest to the query.

        Raises:
            EmbeddingClientError: If the query cannot be embedded
        """
        return await self.ranked_search.search(
            query_text=query_text,
            user_id=scope.user_id.value,
            book_ids=scope.book_ids,
            limits=OWN_CONTENT_LIMITS,
        )
