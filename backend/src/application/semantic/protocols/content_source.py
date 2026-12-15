"""Port for building embeddable text across source modules.

The content source is the one place that reaches into other modules' data to
turn a ``(ContentType, content_id)`` key into the text that gets embedded, and
to enumerate which content units still need embedding. It hands back plain
DTOs; callers never see the source ORM.
"""

from dataclasses import dataclass
from typing import Protocol

from src.application.semantic.content_type import ContentType


@dataclass(frozen=True)
class EmbeddableContent:
    """The text to embed for one content unit."""

    content_type: ContentType
    content_id: int
    user_id: int
    book_id: int | None
    text: str
    content_hash: str


@dataclass(frozen=True)
class PendingContentUnit:
    """A content unit that needs (re-)embedding, keyed by type + id."""

    content_type: ContentType
    content_id: int


class ContentSourceProtocol(Protocol):
    """Builds embeddable text and enumerates content units needing embedding."""

    async def get_embeddable(
        self, content_type: ContentType, content_id: int
    ) -> EmbeddableContent | None:
        """Build one content unit's text, or ``None`` if its source row is gone or marked deleted."""
        ...

    async def get_embeddable_many(
        self, content_type: ContentType, content_ids: list[int]
    ) -> dict[int, EmbeddableContent]:
        """Build the text of many content units of one type, keyed by id.

        Ids whose source row is gone or marked deleted are absent from the result
        rather than mapping to ``None``. Search hydration uses this so a page of
        matches costs one query per content type instead of one per match.
        """
        ...

    async def find_content_units_needing_embedding(
        self, user_id: int, book_id: int | None
    ) -> list[PendingContentUnit]:
        """List the user's content units the backfill has to act on.

        Everything whose embedding is missing, model-stale or content-stale,
        plus any embedding that outlived its source. The second kind comes back
        as work rather than being deleted here: the job finds no source for
        it and prunes it down the same path, so there is no separate delete
        step to keep in step with this one.
        """
        ...
