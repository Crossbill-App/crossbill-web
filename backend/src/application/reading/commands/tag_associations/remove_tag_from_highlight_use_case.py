"""
Use case for removing a tag from a highlight.
"""

import structlog

from src.application.common.transaction import Transaction
from src.application.reading.commands.tag_associations.highlight_in_book import (
    require_highlight_in_book,
)
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.domain.common.value_objects.ids import BookId, HighlightId, TagId, UserId

logger = structlog.get_logger(__name__)


class RemoveTagFromHighlightUseCase:
    """Use case for removing a tag from a highlight."""

    def __init__(
        self,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
    ) -> None:
        self.highlight_store = highlight_store
        self.transaction = transaction

    async def remove_tag(self, book_id: int, highlight_id: int, tag_id: int, user_id: int) -> None:
        """
        Remove a tag from a highlight.

        Args:
            book_id: ID of the book the highlight is in
            highlight_id: ID of the highlight
            tag_id: ID of the tag to remove
            user_id: ID of the user

        Raises:
            HighlightNotFoundError: If the user has no such highlight in the book
        """
        highlight_id_vo = HighlightId(highlight_id)
        tag_id_vo = TagId(tag_id)
        user_id_vo = UserId(user_id)

        await require_highlight_in_book(
            self.highlight_store, BookId(book_id), highlight_id_vo, user_id_vo
        )

        removed = await self.highlight_store.remove_tag_from_highlight(
            highlight_id_vo, tag_id_vo, user_id_vo
        )
        await self.transaction.commit()
        if removed:
            logger.info("removed_tag_from_highlight", highlight_id=highlight_id, tag_id=tag_id)
