"""Protocol for the lock that serializes the Web Reader's writes to one reader's Book."""

from typing import Protocol

from src.domain.common.value_objects.ids import BookId, UserId


class BookLockProtocol(Protocol):
    async def lock(self, book_id: BookId, user_id: UserId) -> None:
        """Hold the reader's Book against another such lock until the transaction ends.

        SQLite ignores row locks, so the test suite cannot show a second writer waiting.
        """
        ...
