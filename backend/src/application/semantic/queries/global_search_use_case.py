"""Read use case for global search: ranked content plus books matched by name."""

from src.application.library.queries.book_list import BookListCriteria, BookListQueryProtocol
from src.application.semantic.content_type import ContentType
from src.application.semantic.queries.ranked_content import (
    BookSearchView,
    GlobalSearchResultsView,
)
from src.application.semantic.queries.ranked_search import RankedSearch
from src.domain.common.value_objects.ids import UserId
from src.feature_flags import is_embeddings_enabled

#: Fixed, not the caller's per-type ``limit``: books sit above the ranked groups.
MAX_BOOK_MATCHES = 5


class GlobalSearchUseCase:
    """Embed the query once, rank each content type separately, and match books by name."""

    def __init__(
        self,
        ranked_search: RankedSearch,
        books: BookListQueryProtocol,
    ) -> None:
        self.ranked_search = ranked_search
        self.books = books

    async def execute(
        self, *, query_text: str, user_id: int, book_id: int | None, limit: int
    ) -> GlobalSearchResultsView:
        """Return the most similar content units of each type, most similar first within each group.

        ``limit`` applies per content type, and a group can come back shorter:
        weak matches are dropped rather than replaced, so a query with nothing
        to match answers with empty groups instead of the least-bad rows.

        Matching books needs no vectors, so a server without an embedding
        provider still answers -- with that group alone.
        """
        books = await self._matching_books(query_text, user_id, book_id)
        if not is_embeddings_enabled():
            return GlobalSearchResultsView(highlights=(), notes=(), digests=(), books=books)

        ranked = await self.ranked_search.search(
            query_text=query_text,
            user_id=user_id,
            book_ids=None if book_id is None else [book_id],
            limits=dict.fromkeys(ContentType, limit),
        )
        return GlobalSearchResultsView(
            highlights=ranked.highlights,
            notes=ranked.notes,
            digests=ranked.digests,
            books=books,
        )

    async def _matching_books(
        self, query_text: str, user_id: int, book_id: int | None
    ) -> tuple[BookSearchView, ...]:
        """Books matched by title or author; none for a search already scoped to one book."""
        if book_id is not None:
            return ()

        page = await self.books.list_books(
            user_id=UserId(user_id),
            offset=0,
            limit=MAX_BOOK_MATCHES,
            criteria=BookListCriteria(search_text=query_text),
        )
        return tuple(
            BookSearchView(
                id=book.id,
                title=book.title,
                authors=book.authors,
                cover_file=book.cover_file,
                cover_blurhash=book.cover_blurhash,
            )
            for book in page.books
        )
