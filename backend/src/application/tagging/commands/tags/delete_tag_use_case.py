"""Use case for deleting tags."""

import structlog

from src.application.common.transaction import Transaction
from src.application.tagging.protocols.tag_store import (
    TagStoreProtocol,
)
from src.domain.common.value_objects.ids import BookId, TagId, UserId

logger = structlog.get_logger(__name__)


class DeleteTagUseCase:
    """Use case for deleting tags."""

    def __init__(
        self,
        tag_store: TagStoreProtocol,
        transaction: Transaction,
    ) -> None:
        self.tag_store = tag_store
        self.transaction = transaction

    async def delete_tag(self, book_id: int, tag_id: int, user_id: int) -> bool:
        """
        Delete a tag.

        Args:
            book_id: ID of the book
            tag_id: ID of the tag to delete
            user_id: ID of the user

        Returns:
            True if deleted, False if the user has no such tag in the book
        """
        success = await self.tag_store.delete_in_book(
            TagId(tag_id), BookId(book_id), UserId(user_id)
        )
        await self.transaction.commit()
        if success:
            logger.info("deleted_tag", tag_id=tag_id, book_id=book_id)

        return success
