"""Semantic Search for a text: the ranked half of every read that embeds a query."""

from collections.abc import Collection, Mapping

from src.application.semantic.content_type import ContentType
from src.application.semantic.protocols.embedding_client import EmbeddingClientProtocol
from src.application.semantic.queries.ranked_content import (
    RankedContentGroupsView,
    SearchHydrationQueryProtocol,
    hydrate_by_content_type,
)
from src.application.semantic.queries.ranking import SEARCH_SCORE_FLOOR, above_floor
from src.application.semantic.queries.semantic_search import SemanticSearchQueryProtocol

#: Bounded because a query costs a model call that is billed by the token, and a
#: longer one would eventually exceed bge-m3's 8K context.
MAX_QUERY_LENGTH = 1000


class RankedSearch:
    def __init__(
        self,
        query: SemanticSearchQueryProtocol,
        client: EmbeddingClientProtocol,
        hydration: SearchHydrationQueryProtocol,
    ) -> None:
        self.query = query
        self.client = client
        self.hydration = hydration

    async def search(
        self,
        *,
        query_text: str,
        user_id: int,
        book_ids: Collection[int] | None,
        limits: Mapping[ContentType, int],
    ) -> RankedContentGroupsView:
        """Embed the text once and rank each content type on its own, leaving out weak matches.

        One scan per type rather than one combined scan: a book with thousands of
        highlights would otherwise fill a single ranked page and the digests would
        never appear.
        """
        [embedding] = (await self.client.embed([query_text])).vectors
        page = {
            content_type: above_floor(
                await self.query.nearest(
                    embedding=embedding,
                    user_id=user_id,
                    book_ids=book_ids,
                    limit=limit,
                    content_type=content_type,
                ),
                SEARCH_SCORE_FLOOR,
            )
            for content_type, limit in limits.items()
        }
        return await hydrate_by_content_type(page, self.hydration, user_id)
