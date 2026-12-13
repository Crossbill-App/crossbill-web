from typing import Protocol

from src.domain.tagging.entities.tag import Tag


class TagStoreProtocol(Protocol):
    """Tag writes that never commit: the calling use case's Transaction does."""

    async def insert(self, tag: Tag, /) -> Tag:
        """Insert a new tag, returned with its id."""
        ...
