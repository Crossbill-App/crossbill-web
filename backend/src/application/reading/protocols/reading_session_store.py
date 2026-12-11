from collections.abc import Sequence
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import UserId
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
