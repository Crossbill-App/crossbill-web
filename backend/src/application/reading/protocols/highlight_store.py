from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.domain.common.value_objects import BookId, ContentHash, HighlightId, UserId
from src.domain.reading import Highlight


@dataclass(frozen=True)
class DeviceEdit:
    """An edit made to a highlight on the e-reader, ready to be written.

    ``koreader_updated_at`` is the device's own timestamp for the edit, kept so a later
    upload from another device can be compared against it and the newer edit kept.
    """

    highlight_id: HighlightId
    koreader_note: str | None
    color: str
    drawing_style: str
    koreader_updated_at: datetime


class HighlightStoreProtocol(Protocol):
    """Highlight writes that never commit: the calling use case's Transaction does."""

    async def find_by_content_hashes(
        self, user_id: UserId, book_id: BookId, hashes: Collection[ContentHash]
    ) -> list[Highlight]:
        """The book's highlights of these hashes in every state, locked until the commit.

        The lock makes two concurrent writes of one passage revive it once.
        """
        ...

    async def insert(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        """Insert new highlights, returned as stored in the order given."""
        ...

    async def save_all(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        """Write changes to stored highlights, returned as stored in the order given."""
        ...

    async def mark_removed_from_devices(
        self, highlight_ids: Collection[HighlightId], user_id: UserId, book_id: BookId
    ) -> list[HighlightId]:
        """Withhold the given highlights from every e-reader, keeping them on the web.

        The ids are unverified caller input; only the returned ones belonged to this
        user's book, were live and were not withheld already.
        """
        ...

    async def apply_device_edits(self, edits: Sequence[DeviceEdit]) -> None:
        """Write the e-reader's note, colour, drawer and edit time onto stored highlights."""
        ...
