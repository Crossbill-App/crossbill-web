from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime as dt
from typing import Protocol

from src.application.library.locations import Locator
from src.domain.common.value_objects import ContentHash
from src.domain.common.value_objects.ids import (
    BookId,
    HighlightId,
    HighlightStyleId,
    TagId,
    UserId,
)
from src.domain.learning.entities import Flashcard
from src.domain.reading import Highlight
from src.domain.tagging import Tag


@dataclass(frozen=True)
class DeviceEdit:
    """An edit made to a highlight on the e-reader, ready to be written.

    ``koreader_updated_at`` is the device's own timestamp for the edit; it is
    stored so that a later upload from another device can be compared against
    it and the newer edit kept.
    """

    highlight_id: HighlightId
    koreader_note: str | None
    highlight_style_id: HighlightStyleId | None
    color: str
    drawing_style: str
    koreader_updated_at: dt


@dataclass(frozen=True)
class NewHighlight:
    """A highlight to insert, with the Readium Locator stored in the same write.

    ``locator`` is ``None`` when the highlight's range has no single Locator.
    """

    highlight: Highlight
    locator: Locator | None


class HighlightRepositoryProtocol(Protocol):
    async def find_by_id(self, highlight_id: HighlightId, user_id: UserId) -> Highlight | None: ...

    async def find_by_ids(self, highlight_ids: list[int], user_id: UserId) -> list[Highlight]: ...

    async def find_by_id_with_relations(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> tuple[Highlight, list[Flashcard], list[Tag]] | None: ...

    async def find_by_book_id(self, book_id: BookId, user_id: UserId) -> list[Highlight]: ...

    async def get_existing_hashes(
        self, user_id: UserId, book_id: BookId, hashes: list[ContentHash]
    ) -> set[ContentHash]: ...

    async def find_by_content_hash(
        self, user_id: UserId, book_id: BookId, content_hash: ContentHash
    ) -> Highlight | None:
        """Load the one highlight of a book carrying this content hash, whatever its state.

        Soft-deleted and device-withheld highlights are included, unlike
        :meth:`find_reconcilable_by_content_hashes`. A unique constraint over
        ``(user_id, book_id, content_hash)`` makes any matching row *the* row
        the same text can be stored as, so a writer that means to dedupe has to
        see the ones a reader has since deleted too -- there is no second row
        for it to create beside them.
        """
        ...

    async def find_reconcilable_by_content_hashes(
        self, user_id: UserId, book_id: BookId, hashes: list[ContentHash]
    ) -> list[Highlight]:
        """Load the highlights matching these hashes that a device push may write to.

        Soft-deleted highlights are excluded, and so are those withheld from
        devices: what the reader deleted on a device stops taking that device's
        edits.
        """
        ...

    async def save(self, highlight: Highlight) -> Highlight:
        """Write changes to a stored highlight; a new one goes through ``insert``.

        Raises:
            HighlightNotFoundError: If the highlight's user owns no highlight with its id
        """
        ...

    async def insert(self, highlights: list[NewHighlight]) -> list[Highlight]:
        """Insert new highlights, each with its Locator, in one commit."""
        ...

    async def bulk_apply_device_edits(self, edits: list[DeviceEdit]) -> int:
        """Write the e-reader's note, style and edit time onto stored highlights."""
        ...

    async def bulk_update_locators(self, locators: Mapping[HighlightId, Locator | None]) -> None:
        """Write the Locator derived again from each stored highlight's xpointers.

        ``None`` records that the highlight's range has no single Locator.
        """
        ...

    async def mark_removed_from_devices(
        self,
        highlight_ids: list[HighlightId],
        user_id: UserId,
        book_id: BookId,
    ) -> list[HighlightId]:
        """Withhold the given highlights from every e-reader, keeping them on the web.

        The requested IDs are unverified caller input; only the returned ones
        belonged to this user's book, were still live and were not already
        withheld. Nothing derived from a highlight -- flashcards, bookmarks,
        embeddings -- is touched.
        """
        ...

    async def restore_to_devices_by_content_hashes(
        self, hashes: list[ContentHash], user_id: UserId, book_id: BookId
    ) -> list[HighlightId]:
        """Let the highlights matching these hashes reach e-readers again.

        Only rows actually withheld are touched, and only those IDs come back;
        a hash matching a live or absent highlight changes nothing.
        """
        ...

    async def restore_deleted_by_content_hashes(
        self, hashes: list[ContentHash], user_id: UserId, book_id: BookId
    ) -> list[HighlightId]:
        """Undo the soft delete of the highlights matching these hashes.

        Only rows actually soft-deleted are touched, and only those IDs come
        back. What the delete cascaded away -- flashcards, bookmarks,
        embeddings -- is gone for good; this brings back the highlight alone.
        """
        ...

    async def soft_delete_by_ids(
        self,
        highlight_ids: list[HighlightId],
        user_id: UserId,
        book_id: BookId,
    ) -> list[HighlightId]:
        """Soft delete the given highlights, returning the IDs actually deleted.

        The requested IDs are unverified caller input; only the returned ones
        passed the user and book check, so only those may drive cleanup of data
        derived from a highlight.
        """
        ...

    # Tag associations (owned by reading; tags themselves live in the tagging module)

    async def add_tag_to_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool: ...

    async def remove_tag_from_highlight(
        self, highlight_id: HighlightId, tag_id: TagId, user_id: UserId
    ) -> bool: ...
