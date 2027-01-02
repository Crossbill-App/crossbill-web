"""Read model for the assistant's search of the text of Books.

These are view DTOs, not domain entities: they exist to be rendered and must
never be fed back into a command. See ``docs/adr/0001-read-models-and-query-services.md``.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol

from src.domain.common.value_objects.ids import UserId


@dataclass(frozen=True)
class ChunkView:
    """A Chunk, named by its xpoints: its id is gone once the Book is indexed again."""

    book_id: int
    book_title: str
    chapter_id: int | None
    chapter_name: str | None
    start_xpoint: str
    end_xpoint: str
    start_offset: int
    text: str
    overlaps_highlight: bool


@dataclass(frozen=True)
class BookTextSearchView:
    """What a search found, and which Books of its scope it could search at all."""

    #: The Chunks of one Chapter together and in reading order, the Chapter of the closest first.
    chapters: tuple[tuple[ChunkView, ...], ...]
    searched_book_ids: frozenset[int]
    unindexed_book_ids: frozenset[int]


class BookTextSearchQueryProtocol(Protocol):
    async def indexed_book_ids(self, user_id: UserId) -> frozenset[int]:
        """The user's Books that have a Text Index for the current embedding model."""
        ...

    async def closest_chunks(
        self,
        *,
        embedding: list[float],
        user_id: UserId,
        book_ids: Collection[int],
        limit: int,
    ) -> list[ChunkView]:
        """The Chunks of these Books closest to the embedding, the closest first."""
        ...
