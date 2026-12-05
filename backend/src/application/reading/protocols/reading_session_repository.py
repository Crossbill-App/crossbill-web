from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects.ids import BookId, HighlightId, ReadingSessionId, UserId
from src.domain.reading import ReadingSession


@dataclass
class BulkCreateResult:
    """Result of bulk create operation for reading sessions."""

    created_count: int
    # The sessions passed in that were created, carrying their stored ids.
    created_sessions: list[ReadingSession]


class ReadingSessionRepositoryProtocol(Protocol):
    async def bulk_create(
        self,
        user_id: UserId,
        sessions: Sequence[tuple[ReadingSession, Locator | None]],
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

    async def save(self, session: ReadingSession) -> ReadingSession:
        """Insert a session, or update the one it already is.

        Inserts its new Page Views in the same commit. Returns the session with its
        real id, which the caller must use: the one passed in keeps the placeholder
        and its Page Views, and saving that again inserts both a second time.

        Raises:
            ReadingSessionNotFoundError: If the session names a row that is gone.
        """
        ...

    async def add_page_views(self, session: ReadingSession) -> None:
        """Insert the session's new Page Views, leaving the stored session row as it is."""
        ...

    async def has_page_views(self, session_id: ReadingSessionId) -> bool:
        """Whether any Page View is stored on the session."""
        ...

    async def delete(self, session_id: ReadingSessionId, user_id: UserId) -> None:
        """Delete one of the user's sessions, with its Page Views; a missing one is no error."""
        ...

    async def bulk_update_locators(
        self,
        locators: Mapping[ReadingSessionId, tuple[Locator | None, Locator | None]],
    ) -> None:
        """Write both endpoints' derived Locators onto stored sessions, as (start, end)."""
        ...

    async def record_locator(self, session_id: ReadingSessionId, locator: Locator) -> None:
        """Write where a session has reached, as the reader that is in it said it.

        For a reader that reports its own Locators, so nothing is derived back
        from the xpointer it was converted to. ``start_locator`` is filled only
        while it is still empty: a session keeps the place it opened at while its
        end follows the reader.
        """
        ...

    async def link_highlights_to_sessions(
        self,
        session_highlight_pairs: list[tuple[ReadingSessionId, HighlightId]],
    ) -> int: ...
