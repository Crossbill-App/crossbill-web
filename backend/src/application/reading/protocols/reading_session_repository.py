from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import BookId, ReadingSessionId, UserId
from src.domain.reading import ReadingSession


@dataclass
class BulkCreateResult:
    """Result of bulk create operation for reading sessions."""

    created_count: int
    # The sessions passed in that were created, carrying their stored ids.
    created_sessions: list[ReadingSession]


class ReadingSessionRepositoryProtocol(Protocol):
    """Every write that stores Page Views links their session, in the same commit, to its
    book's highlights whose start lies inside one of them."""

    async def bulk_create(
        self,
        user_id: UserId,
        sessions: Sequence[tuple[ReadingSession, Locator]],
    ) -> BulkCreateResult:
        """Insert the sessions whose content hash is new, each with its Page Views and the
        Locator of where it stopped, in one commit. Of one hash, the first is stored."""
        ...

    async def find_by_book_id(
        self, book_id: BookId, user_id: UserId, limit: int, offset: int
    ) -> list[ReadingSession]: ...

    async def find_by_id(
        self, session_id: ReadingSessionId, user_id: UserId
    ) -> ReadingSession | None:
        """Return one of the user's sessions, or ``None`` if they have no such session."""
        ...

    async def add(self, session: ReadingSession, stopped_locator: Locator) -> ReadingSession:
        """Insert a new session, with the Locator of where it stopped and its new Page
        Views, in one commit.

        Returns the session with its real id, which the caller must use: the one passed
        in keeps the placeholder and its Page Views.
        """
        ...

    async def save(self, session: ReadingSession, stopped_locator: Locator | None) -> None:
        """Update the stored session it is, and insert its new Page Views, in one commit.

        ``stopped_locator`` is the Locator of where it now stops, ``None`` when its stop
        did not move.

        Raises:
            ReadingSessionNotFoundError: If the session names a row that is gone.
        """
        ...

    async def add_page_views(self, session: ReadingSession) -> None:
        """Insert the session's new Page Views, leaving the stored session row as it is."""
        ...

    async def stored_reading_time(self, session_id: ReadingSessionId) -> timedelta:
        """The summed duration of the Page Views stored on the session; zero for none."""
        ...

    async def delete(self, session_id: ReadingSessionId, user_id: UserId) -> None:
        """Delete one of the user's sessions, with its Page Views; a missing one is no error."""
        ...

    async def bulk_update_locators(
        self,
        locators: Mapping[ReadingSessionId, Locator],
    ) -> None:
        """Write the derived Locator of where each session stopped onto stored sessions."""
        ...
