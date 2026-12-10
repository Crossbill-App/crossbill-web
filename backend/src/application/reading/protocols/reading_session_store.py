from collections.abc import Sequence
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import ReadingSessionId, UserId
from src.domain.reading import ReadingSession


class ReadingSessionStoreProtocol(Protocol):
    """Every write of a Reading Session, for the recorder alone.

    No method commits: the use case that called the recorder does. Every method that
    stores Page Views links their session to its book's highlights whose start lies
    inside one of them.
    """

    async def create_sessions(
        self,
        user_id: UserId,
        sessions: Sequence[tuple[ReadingSession, Locator]],
    ) -> int:
        """Insert the sessions whose content hash is new, each with its Page Views and
        the Locator of where it stopped, returning how many that was. Of one hash, the
        first is stored."""
        ...

    async def load(self, session_id: ReadingSessionId, user_id: UserId) -> ReadingSession | None:
        """One of the user's sessions with what the store holds of its Page Views, or
        ``None`` if they have no such session."""
        ...

    async def insert(self, session: ReadingSession, stop: Locator) -> ReadingSessionId:
        """Insert a new session with the Locator of where it stopped and its new Page
        Views, returning the id it was stored under."""
        ...

    async def update(self, session: ReadingSession, stop: Locator | None) -> bool:
        """Rewrite the stored session and insert its new Page Views.

        ``stop`` is the Locator of where it now stops, ``None`` when its stop did not
        move. ``False`` when the session names a row that is gone, and nothing is
        written.
        """
        ...

    async def add_page_views(self, session: ReadingSession) -> None:
        """Insert the session's new Page Views, leaving the stored session row as it is."""
        ...

    async def delete(self, session: ReadingSession) -> None:
        """Delete the session with its Page Views; a missing one is no error."""
        ...
