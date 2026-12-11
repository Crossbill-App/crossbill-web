from collections.abc import Mapping
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import BookId, ReadingSessionId, UserId
from src.domain.reading import ReadingSession


class ReadingSessionRepositoryProtocol(Protocol):
    """Reading Sessions as the locator backfill reads and amends them.

    Sessions are recorded through ``ReadingSessionStoreProtocol``.
    """

    async def find_by_book_id(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> list[ReadingSession]: ...

    async def bulk_update_locators(
        self,
        locators: Mapping[ReadingSessionId, Locator],
    ) -> None:
        """Write the derived Locator of where each session stopped onto stored sessions."""
        ...
