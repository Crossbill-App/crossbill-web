from collections.abc import Mapping
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import BookId, ReadingSessionId, UserId
from src.domain.reading import ReadingSession


class ReadingSessionRepositoryProtocol(Protocol):
    """Reads of stored Reading Sessions, and the Locator derived for them afterwards.

    Sessions are written through ``ReadingSessionStoreProtocol``, by the recorder.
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
