"""Read use case for the assistant's search of the text of Books."""

import time
from collections import defaultdict
from collections.abc import Sequence
from itertools import accumulate

import structlog

from src.application.library.queries.book_list import BookListQueryProtocol
from src.application.semantic.protocols.embedding_client import EmbeddingClientProtocol
from src.application.semantic.queries.book_text_search import (
    BookTextSearchQueryProtocol,
    BookTextSearchView,
    ChunkView,
)
from src.application.semantic.queries.search_scope import SearchScope

logger = structlog.get_logger(__name__)

# 8,000 tokens of 4.1 characters, as bge-m3 counts them in English and Finnish text.
_MAX_CHARACTERS = 32_800
#: Holds the number of entries down where most Chunks are only a few words long.
_MAX_CHUNKS = 200


class BookTextSearchUseCase:
    def __init__(
        self,
        query: BookTextSearchQueryProtocol,
        client: EmbeddingClientProtocol,
        books: BookListQueryProtocol,
    ) -> None:
        self.query = query
        self.client = client
        self.books = books

    async def execute(self, *, query_text: str, scope: SearchScope) -> BookTextSearchView:
        """The Chunks in the scope closest to the query, however far from it they are.

        Raises:
            EmbeddingClientError: If the query cannot be embedded
        """
        in_scope = (
            await self.books.list_ids(scope.user_id) if scope.book_ids is None else scope.book_ids
        )
        searched = in_scope & await self.query.indexed_book_ids(scope.user_id)
        chunks = await self._closest_chunks(query_text, scope, searched) if searched else []
        return BookTextSearchView(
            chapters=_by_chapter(chunks),
            searched_book_ids=searched,
            unindexed_book_ids=in_scope - searched,
        )

    async def _closest_chunks(
        self, query_text: str, scope: SearchScope, book_ids: frozenset[int]
    ) -> list[ChunkView]:
        started = time.monotonic()
        [embedding] = (await self.client.embed([query_text])).vectors
        embedded = time.monotonic()
        closest = await self.query.closest_chunks(
            embedding=embedding, user_id=scope.user_id, book_ids=book_ids, limit=_MAX_CHUNKS
        )
        ranked = time.monotonic()
        chunks = _within_size(closest)
        logger.info(
            "book_text_searched",
            books=len(book_ids),
            chunks=len(chunks),
            embedding_seconds=round(embedded - started, 3),
            ranking_seconds=round(ranked - embedded, 3),
        )
        return chunks


def _within_size(closest_first: Sequence[ChunkView]) -> list[ChunkView]:
    sizes = accumulate(len(chunk.text) for chunk in closest_first)
    return [
        chunk for chunk, size in zip(closest_first, sizes, strict=True) if size <= _MAX_CHARACTERS
    ]


def _by_chapter(closest_first: Sequence[ChunkView]) -> tuple[tuple[ChunkView, ...], ...]:
    chapters: defaultdict[tuple[int, int | None], list[ChunkView]] = defaultdict(list)
    for chunk in closest_first:
        chapters[chunk.book_id, chunk.chapter_id].append(chunk)
    return tuple(
        tuple(sorted(chunks, key=lambda chunk: chunk.start_offset)) for chunks in chapters.values()
    )
