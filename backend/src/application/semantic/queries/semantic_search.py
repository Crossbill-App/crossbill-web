"""Read model for semantic (nearest-neighbour) search over content embeddings.

These are view DTOs and a query port, not domain types: an embedding row is
derived data with no aggregate (ADR-0002). ``score`` is cosine *similarity* --
higher means more similar -- so callers never see raw distances. Its range is
``[-1, 1]``: pgvector's ``<=>`` yields cosine distance in ``[0, 2]`` and the
adapter reports ``1 - distance``. In practice text embeddings cluster well above
zero, but nothing clamps the value, so do not treat it as a ``[0, 1]`` fraction.
"""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Protocol

from src.application.semantic.content_type import ContentType


@dataclass(frozen=True)
class SemanticSearchMatch:
    """One nearest-neighbour match, before its source text is hydrated."""

    content_type: ContentType
    content_id: int
    book_id: int | None
    score: float


@dataclass(frozen=True)
class SubjectEmbedding:
    """The stored vector of the content unit a related search ranks against, and its book.

    ``book_id`` rides along because the ranking rules need it to tell a
    neighbour in the same book from one elsewhere in the library, and asking for
    it separately would be a second round trip for a column the same row
    already holds. It is NULL under the same rule as any other embedding row: a
    note linked to zero or several books has no single book.
    """

    vector: list[float]
    book_id: int | None


class SemanticSearchQueryProtocol(Protocol):
    """Port for the nearest-neighbour scan over the embeddings index."""

    async def nearest(
        self,
        *,
        embedding: list[float],
        user_id: int,
        book_ids: Collection[int] | None,
        limit: int,
        content_type: ContentType | None = None,
        exclude: tuple[ContentType, int] | None = None,
    ) -> list[SemanticSearchMatch]:
        """Rank the user's embeddings by similarity to ``embedding``, most similar first.

        ``book_ids`` narrows the scan to content of any of those books; ``None``
        scans the whole library.

        ``content_type`` narrows the scan to one type of content unit; ``None`` scans
        every type. The grouped search runs one scan per type so no type can
        crowd the others out of a single ranked page.
        """
        ...

    async def get_subject(
        self, *, content_type: ContentType, content_id: int, user_id: int
    ) -> SubjectEmbedding | None:
        """Return a content unit's stored vector and book, or ``None`` if it is not embedded."""
        ...
