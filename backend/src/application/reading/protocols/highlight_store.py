from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from src.domain.common.value_objects import BookId, ContentHash, HighlightId, TagId, UserId
from src.domain.reading import Highlight


@dataclass(frozen=True)
class EreaderEdit:
    """An edit made to a highlight on the e-reader, ready to be written.

    ``ereader_updated_at`` is the e-reader's own timestamp for the edit, kept so a later
    Push from another e-reader can be compared against it and the newer edit kept.
    """

    highlight_id: HighlightId
    highlight_note: str | None
    color: str
    drawing_style: str
    ereader_updated_at: datetime


class HighlightStoreProtocol(Protocol):
    """Highlights, whose writes never commit: the calling use case's Transaction does."""

    async def find_by_id(self, highlight_id: HighlightId, user_id: UserId) -> Highlight | None:
        """The user's highlight in any state, or ``None`` if they have no such highlight."""
        ...

    async def find_by_ids(self, highlight_ids: list[int], user_id: UserId) -> list[Highlight]:
        """The user's highlights among these ids, in any state."""
        ...

    async def find_by_content_hashes(
        self, user_id: UserId, book_id: BookId, hashes: Collection[ContentHash]
    ) -> list[Highlight]:
        """The book's highlights of these hashes in every state, locked until the commit.

        The lock makes two concurrent writes of one passage revive it once.
        """
        ...

    async def find_by_ids_in_book(
        self, user_id: UserId, book_id: BookId, highlight_ids: Collection[HighlightId]
    ) -> list[Highlight]:
        """The book's highlights among these ids in every state, locked until the commit.

        The lock makes two concurrent calls withhold one highlight once. The ids are
        unverified caller input; those of no highlight in this user's book are left out.
        """
        ...

    async def insert(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        """Insert new highlights, returned as stored in the order given."""
        ...

    async def insert_unless_stored(self, highlight: Highlight) -> Highlight | None:
        """Insert a new highlight, returned as stored, or ``None`` if the book already
        holds one of its passage in any state."""
        ...

    async def save_all(self, highlights: Sequence[Highlight]) -> list[Highlight]:
        """Write changes to stored highlights, returned as stored in the order given.

        Raises:
            HighlightNotFoundError: If a highlight's user owns no highlight with its id
        """
        ...

    async def apply_ereader_edits(self, edits: Sequence[EreaderEdit]) -> None:
        """Write the e-reader's Highlight Note, colour, drawing style and edit time.

        Each edit lands on the stored highlight it names.
        """
        ...

    async def delete_by_ids(
        self,
        highlight_ids: list[HighlightId],
        user_id: UserId,
        book_id: BookId,
    ) -> list[HighlightId]:
        """Delete the given highlights, returning the IDs actually deleted.

        The requested IDs are unverified caller input; only the returned ones
        passed the user and book check, so only those may drive cleanup of data
        derived from a highlight.
        """
        ...

    # Reading owns which tags a highlight has; the tags themselves live in the tagging module.

    async def add_tag_to_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool: ...

    async def remove_tag_from_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool: ...
