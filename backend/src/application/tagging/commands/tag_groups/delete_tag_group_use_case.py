"""
Use case for deleting a tag group.
"""

import structlog

from src.application.common.transaction import Transaction
from src.application.tagging.protocols.tag_store import (
    TagStoreProtocol,
)
from src.domain.common.value_objects.ids import TagGroupId, UserId

logger = structlog.get_logger(__name__)


class DeleteTagGroupUseCase:
    """Use case for deleting a tag group."""

    def __init__(
        self,
        tag_store: TagStoreProtocol,
        transaction: Transaction,
    ) -> None:
        self.tag_store = tag_store
        self.transaction = transaction

    async def delete_group(self, group_id: int, user_id: int) -> bool:
        """
        Delete a tag group (nullifies tag associations).

        Args:
            group_id: ID of the group to delete
            user_id: ID of the user

        Returns:
            True if deleted, False if not found
        """
        group_id_vo = TagGroupId(group_id)

        success = await self.tag_store.delete_group(group_id_vo, UserId(user_id))
        await self.transaction.commit()
        if success:
            logger.info("deleted_tag_group", group_id=group_id)

        return success
