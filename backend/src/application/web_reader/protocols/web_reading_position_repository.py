"""Port for the store behind a book's last web-reader position."""

from typing import Protocol

from src.domain.common.value_objects import BookId, UserId
from src.domain.web_reader.entities.web_reading_position import WebReadingPosition


class WebReadingPositionRepositoryProtocol(Protocol):
    """Persistence for :class:`WebReadingPosition`, one row per reader and book.

    Nothing here commits: a write is committed with the Page Views it carries.
    """

    async def find_for_book(self, book_id: BookId, user_id: UserId) -> WebReadingPosition | None:
        """Return where this reader last was in this book, or ``None`` if never here."""
        ...

    async def record(self, position: WebReadingPosition) -> WebReadingPosition | None:
        """Store the position if it is the newest one, in one statement.

        One statement rather than a read, a decision and a write: two tabs turn
        pages independently, and a decision taken between two round trips is one
        both writers can take. So both questions the write depends on -- *is
        there a row yet* and *is this newer than what is in it* -- are the
        database's to answer, at the moment of writing. ``updated_at`` decides
        whether the write happens at all; ``recorded_at`` decides whether it
        moves the position.

        Returns:
            What is now stored, or ``None`` when a newer observation is already
            there and this write changed nothing.
        """
        ...
