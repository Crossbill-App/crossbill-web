from typing import Protocol

from src.domain.common.value_objects.ids import BookId, TagGroupId, TagId, UserId
from src.domain.tagging.entities.tag import Tag
from src.domain.tagging.entities.tag_group import TagGroup


class TagStoreProtocol(Protocol):
    """Tags and tag groups; no write commits: the calling use case's Transaction does."""

    # Tags

    async def find_by_id(self, tag_id: TagId, /, user_id: UserId) -> Tag | None: ...

    async def find_by_ids(self, tag_ids: list[int], /, user_id: UserId) -> list[Tag]: ...

    async def find_by_book_and_name(
        self, book_id: BookId, name: str, user_id: UserId
    ) -> Tag | None: ...

    async def find_by_book(self, book_id: BookId, user_id: UserId) -> list[Tag]:
        """The book's tags linked to a live highlight or to a note, by name."""
        ...

    async def insert(self, tag: Tag, /) -> Tag:
        """Insert a new tag, returned with its id."""
        ...

    async def update(self, tag: Tag, /) -> Tag:
        """Write changes to a stored tag, returned as stored.

        Raises:
            TagNotFoundError: If the tag's user owns no tag with its id
        """
        ...

    async def delete_in_book(self, tag_id: TagId, book_id: BookId, user_id: UserId) -> bool:
        """Delete a user's tag in one book, returning whether a row was removed."""
        ...

    # Tag groups

    async def find_group_by_id(self, group_id: TagGroupId, book_id: BookId) -> TagGroup | None: ...

    async def find_group_by_name(self, book_id: BookId, name: str) -> TagGroup | None: ...

    async def insert_group(self, group: TagGroup, /) -> TagGroup:
        """Insert a new tag group, returned with its id."""
        ...

    async def update_group(self, group: TagGroup, /) -> TagGroup:
        """Write changes to a stored tag group, returned as stored.

        Raises:
            TagGroupNotFoundError: If the group's book has no tag group with its id
        """
        ...

    async def delete_group(self, group_id: TagGroupId, user_id: UserId) -> bool:
        """Delete a tag group of one of the user's books, returning whether a row was removed."""
        ...
