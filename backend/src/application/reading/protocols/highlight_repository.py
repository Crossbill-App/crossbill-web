from typing import Protocol

from src.domain.common.value_objects.ids import (
    HighlightId,
    UserId,
)
from src.domain.learning.entities import Flashcard
from src.domain.reading import Highlight
from src.domain.tagging import Tag


class HighlightRepositoryProtocol(Protocol):
    async def find_by_id(self, highlight_id: HighlightId, user_id: UserId) -> Highlight | None: ...

    async def find_by_ids(self, highlight_ids: list[int], user_id: UserId) -> list[Highlight]: ...

    async def find_by_id_with_relations(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> tuple[Highlight, list[Flashcard], list[Tag]] | None:
        """The highlight, its flashcards and its tags as stored.

        Reads over the session's copies, so call it only after the request's writes commit.
        """
        ...
