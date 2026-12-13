"""Use case for updating a tag's name and tag group."""

from dataclasses import dataclass

import structlog

from src.application.common.ownership import require_belongs_to_book
from src.application.common.transaction import Transaction
from src.application.tagging.protocols.tag_store import (
    TagStoreProtocol,
)
from src.domain.common.value_objects.ids import BookId, TagGroupId, TagId, UserId
from src.domain.tagging.entities.tag import Tag
from src.domain.tagging.exceptions import (
    DuplicateTagNameError,
    TagGroupNotFoundError,
    TagNotFoundError,
)

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class KeepTagGroup:
    """Leave the tag in whichever tag group it is in, if any."""


@dataclass(frozen=True)
class MoveToTagGroup:
    """Put the tag in one of its book's tag groups."""

    tag_group_id: TagGroupId


@dataclass(frozen=True)
class RemoveFromTagGroup:
    """Take the tag out of its tag group."""


type TagGroupChange = KeepTagGroup | MoveToTagGroup | RemoveFromTagGroup


class UpdateTagUseCase:
    """Use case for updating a tag's name and tag group."""

    def __init__(
        self,
        tag_store: TagStoreProtocol,
        transaction: Transaction,
    ) -> None:
        self.tag_store = tag_store
        self.transaction = transaction

    async def update_tag(
        self,
        book_id: int,
        tag_id: int,
        user_id: int,
        new_name: str | None,
        group_change: TagGroupChange,
    ) -> Tag:
        """
        Rename a tag and change its tag group, saving both together.

        Args:
            book_id: ID of the book the tag belongs to
            tag_id: ID of the tag to update
            user_id: ID of the user
            new_name: New name for the tag, or None to keep the current one
            group_change: What happens to the tag's tag group

        Returns:
            Updated tag entity

        Raises:
            TagNotFoundError: If tag not found or belongs to another book
            DuplicateTagNameError: If the book already has a tag with the new name
            TagGroupNotFoundError: If the target tag group is not in the tag's book
        """
        user_id_vo = UserId(user_id)
        book_id_vo = BookId(book_id)

        tag = await self.tag_store.find_by_id(TagId(tag_id), user_id_vo)
        if not tag:
            raise TagNotFoundError(tag_id)

        require_belongs_to_book(tag, book_id_vo, lambda: TagNotFoundError(tag_id))

        if new_name is not None:
            await self._rename(tag, new_name, user_id_vo)

        match group_change:
            case KeepTagGroup():
                pass
            case MoveToTagGroup(tag_group_id=tag_group_id):
                if not await self.tag_store.find_group_by_id(tag_group_id, book_id_vo):
                    raise TagGroupNotFoundError(tag_group_id.value)
                tag.update_group(tag_group_id)
            case RemoveFromTagGroup():
                tag.update_group(None)

        tag = await self.tag_store.update(tag)
        await self.transaction.commit()

        logger.info("updated_tag", tag_id=tag_id, tag_group_id=tag.tag_group_id)
        return tag

    async def _rename(self, tag: Tag, new_name: str, user_id: UserId) -> None:
        if new_name.strip() != tag.name:
            existing = await self.tag_store.find_by_book_and_name(
                tag.book_id, new_name.strip(), user_id
            )
            if existing:
                raise DuplicateTagNameError(new_name)

        tag.rename(new_name)
