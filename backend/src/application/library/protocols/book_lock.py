"""Protocol for the lock that serializes the writes that touch one reader's Book and its rows."""

from typing import Protocol

from src.domain.common.value_objects.ids import BookId, UserId


class BookLockProtocol(Protocol):
    async def lock(self, book_id: BookId, user_id: UserId) -> bool:
        """Hold the User's Book against another such lock, and against its deletion,
        until the transaction ends. ``False`` when the Book is gone.

        SQLite ignores row locks, so the test suite cannot show a second writer waiting.
        """
        ...
