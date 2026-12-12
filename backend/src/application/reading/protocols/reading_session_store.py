from collections.abc import Sequence
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import BookId, ReadingSessionId, UserId
from src.domain.reading import ReadingSession


class ReadingSessionStoreProtocol(Protocol):
    """Writes Reading Sessions inside a transaction the calling use case commits; no
    method commits. Every write that stores Page Views links their session to its book's
    highlights whose start lies inside one of them."""

    async def create_sessions(
        self,
        user_id: UserId,
        sessions: Sequence[tuple[ReadingSession, Locator]],
    ) -> int:
        """Insert the sessions whose content hash is new, each with its Page Views and the
        Locator of where it stopped, and return how many were inserted. Of one hash, the
        first is stored."""
        ...

    async def find_latest(
        self, book_id: BookId, user_id: UserId, device_id: str
    ) -> ReadingSession | None:
        """The session of the reader, book and device that started last."""
        ...

    async def insert(self, session: ReadingSession, stop: Locator) -> ReadingSessionId:
        """Insert a new session with its Page Views and the Locator of where it stopped."""
        ...

    async def update(self, session: ReadingSession, stop: Locator) -> None:
        """Write the session's row and the Locator of where it now stops, and insert its new
        Page Views.

        Raises:
            ReadingSessionNotFoundError: If the session's row is gone.
        """
        ...
