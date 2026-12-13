"""
Use case for adding an existing tag to a highlight by ID.
"""

import structlog

from src.application.common.transaction import Transaction
from src.application.reading.commands.tag_associations.highlight_in_book import (
    require_highlight_in_book,
)
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.application.tagging.protocols.tag_store import (
    TagStoreProtocol,
)
from src.domain.common.value_objects.ids import BookId, HighlightId, TagId, UserId
from src.domain.tagging.exceptions import TagNotFoundError

logger = structlog.get_logger(__name__)


class AddTagToHighlightByIdUseCase:
    """Use case for adding an existing tag to a highlight by ID."""

    def __init__(
        self,
        highlight_store: HighlightStoreProtocol,
        transaction: Transaction,
        tag_store: TagStoreProtocol,
    ) -> None:
        self.highlight_store = highlight_store
        self.transaction = transaction
        self.tag_store = tag_store

    async def add_tag(self, book_id: int, highlight_id: int, tag_id: int, user_id: int) -> None:
        """
        Add an existing tag to a highlight.

        Args:
            book_id: ID of the book the highlight is in
            highlight_id: ID of the highlight
            tag_id: ID of the tag to add
            user_id: ID of the user

        Raises:
            HighlightNotFoundError: If the user has no such highlight in the book
            TagNotFoundError: If the user has no such tag
            TagFromAnotherBookError: If the tag belongs to another book
        """
        highlight_id_vo = HighlightId(highlight_id)
        tag_id_vo = TagId(tag_id)
        user_id_vo = UserId(user_id)

        highlight = await require_highlight_in_book(
            self.highlight_store, BookId(book_id), highlight_id_vo, user_id_vo
        )

        tag = await self.tag_store.find_by_id(tag_id_vo, user_id_vo)
        if not tag:
            raise TagNotFoundError(tag_id)

        # Use domain entity to validate
        highlight.add_tag(tag.book_id)

        added = await self.highlight_store.add_tag_to_highlight(
            highlight_id_vo, tag_id_vo, user_id_vo
        )
        await self.transaction.commit()
        if added:
            logger.info("added_tag_to_highlight", highlight_id=highlight_id, tag_id=tag_id)
