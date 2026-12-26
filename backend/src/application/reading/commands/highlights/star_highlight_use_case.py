"""Star a highlight, or take its Star away."""

import structlog

from src.application.common.ownership import require_book
from src.application.common.transaction import Transaction
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.reading.commands.highlight_in_book import (
    require_live_highlight_for_update,
)
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.domain.common.value_objects import BookId, HighlightId, UserId

logger = structlog.get_logger(__name__)


class StarHighlightUseCase:
    """Set whether one highlight is starred."""

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
    ) -> None:
        self.book_repository = book_repository
        self.highlight_store = highlight_store
        self.transaction = transaction

    async def set_starred(
        self, book_id: int, highlight_id: int, user_id: int, *, starred: bool
    ) -> None:
        """Star or unstar the highlight; one already so stays as it is.

        Raises:
            BookNotFoundError: If the user has no such book.
            HighlightNotFoundError: If the book holds no such live highlight.
        """
        user = UserId(user_id)
        book = BookId(book_id)
        await require_book(self.book_repository, book, user)

        highlight = await require_live_highlight_for_update(
            self.highlight_store, book, HighlightId(highlight_id), user
        )
        highlight.set_starred(starred)
        await self.highlight_store.save_all([highlight])
        await self.transaction.commit()

        logger.info(
            "highlight_star_set", book_id=book_id, highlight_id=highlight_id, starred=starred
        )
