from collections.abc import Sequence
from typing import Protocol

from src.domain.common.value_objects.ids import BookId, ReadingSessionId, UserId
from src.domain.reading import ReadingSession


class ReadingSessionStoreProtocol(Protocol):
    """Writes Reading Sessions inside a transaction the calling use case commits; no
    method commits. Every write that stores Page Views links their Reading Session to its book's
    highlights whose start lies inside one of them."""

    async def create_reading_sessions(
        self,
        user_id: UserId,
        reading_sessions: Sequence[ReadingSession],
    ) -> int:
        """Insert the Reading Sessions whose content hash is new, each with its Page Views, and
        return how many were inserted. Of one hash, the first is stored."""
        ...

    async def find_latest(
        self, book_id: BookId, user_id: UserId, device_id: str
    ) -> ReadingSession | None:
        """The Reading Session of the reader, book and device that started last."""
        ...

    async def insert(self, reading_session: ReadingSession) -> ReadingSessionId:
        """Insert a new Reading Session with its Page Views."""
        ...

    async def update(self, reading_session: ReadingSession) -> None:
        """Write the Reading Session's row and insert its new Page Views.

        Raises:
            ReadingSessionNotFoundError: If the Reading Session's row is gone.
        """
        ...
