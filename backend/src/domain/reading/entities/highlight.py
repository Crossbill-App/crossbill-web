"""
Highlight aggregate root.

Encapsulates all business rules for managing highlights.
"""

from __future__ import annotations

import datetime as dt_module
from dataclasses import dataclass, field
from datetime import UTC
from typing import Final

from src.domain.common.aggregate_root import AggregateRoot
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import (
    BookId,
    ChapterId,
    CharacterRange,
    ContentHash,
    HighlightId,
    UserId,
    XPointRange,
)
from src.domain.reading.exceptions import TagFromAnotherBookError
from src.domain.reading.value_objects.highlight_label import LabelableColor

# What a highlight is drawn in when whoever made it named no colour or drawing style.
DEFAULT_COLOR: Final = "gray"
# The drawer KOReader uses unless the reader picked another.
DEFAULT_DRAWING_STYLE: Final = "lighten"


@dataclass
class Highlight(AggregateRoot[HighlightId]):
    """
    Highlight aggregate root.

    Represents a text highlight from an e-reader with optional annotations.

    Business Rules:
    - Cannot have empty text
    - Content hash is computed from text (for deduplication)
    - Soft deletion is supported (deleted_at timestamp)
    - Removal from devices is separate: the highlight stays on the web
    - Tags can be added/removed
    """

    # Identity
    id: HighlightId
    user_id: UserId
    book_id: BookId

    # Content
    text: str
    content_hash: ContentHash = field(init=False)

    # Place in the book: the xpoints are canonical, the offsets derived from them
    xpoints: XPointRange
    offsets: CharacterRange
    chapter_id: ChapterId | None = None

    # Style
    # The e-reader's own names, kept as sent so they can be synced back.
    color: str = DEFAULT_COLOR
    drawing_style: str = DEFAULT_DRAWING_STYLE

    # Metadata
    # Reader-local wall clock with no offset: the e-reader does not send one, so
    # none is invented here. Ordering across timezones is approximate.
    datetime: dt_module.datetime = field(kw_only=True)
    koreader_updated_at: dt_module.datetime | None = None  # Last edit on the device
    koreader_note: str | None = None  # Note written on the e-reader; not the Notes module
    origin_device_id: str | None = None  # Device the highlight was uploaded from
    created_at: dt_module.datetime = field(default_factory=lambda: dt_module.datetime.now(UTC))
    updated_at: dt_module.datetime = field(default_factory=lambda: dt_module.datetime.now(UTC))
    deleted_at: dt_module.datetime | None = None
    # Set when the user deleted the highlight on an e-reader: it stays on the web,
    # with its flashcards and bookmarks, but is withheld from every device's pull.
    removed_from_devices_at: dt_module.datetime | None = None

    # Relationships
    _tag_ids: list[int] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        """Derive the content hash from the text."""
        self.content_hash = Highlight.content_hash_of(self.text)

    @staticmethod
    def content_hash_of(text: str) -> ContentHash:
        """The content hash a highlight of this text carries, which a book holds once."""
        return ContentHash.compute(text)

    # Query methods

    def is_deleted(self) -> bool:
        """Check if this highlight has been soft-deleted."""
        return self.deleted_at is not None

    def is_removed_from_devices(self) -> bool:
        """Check if this highlight has been withheld from the e-reader pull."""
        return self.removed_from_devices_at is not None

    # Command methods (state changes)

    def soft_delete(self) -> None:
        """
        Soft delete this highlight.

        Raises:
            DomainError: If highlight is already deleted
        """
        if self.is_deleted():
            raise DomainError(f"Highlight {self.id} is already deleted")

        self.deleted_at = dt_module.datetime.now(UTC)

    def restore(self) -> None:
        """
        Restore a soft-deleted highlight.

        Raises:
            DomainError: If highlight is not deleted
        """
        if not self.is_deleted():
            raise DomainError(f"Highlight {self.id} is not deleted")

        self.deleted_at = None

    def remove_from_devices(self) -> None:
        """
        Withhold this highlight from every e-reader, keeping it on the web.

        Raises:
            DomainError: If highlight is already removed from devices
        """
        if self.is_removed_from_devices():
            raise DomainError(f"Highlight {self.id} is already removed from devices")

        self.removed_from_devices_at = dt_module.datetime.now(UTC)

    def restore_to_devices(self) -> None:
        """
        Let this highlight reach e-readers again.

        Raises:
            DomainError: If highlight is not removed from devices
        """
        if not self.is_removed_from_devices():
            raise DomainError(f"Highlight {self.id} is not removed from devices")

        self.removed_from_devices_at = None

    def revive(self) -> None:
        """
        Bring back a highlight the reader marked again: on the web and on every device.

        Raises:
            DomainError: If highlight is neither deleted nor removed from devices
        """
        if not (self.is_deleted() or self.is_removed_from_devices()):
            raise DomainError(f"Highlight {self.id} is neither deleted nor removed from devices")

        self.deleted_at = None
        self.removed_from_devices_at = None

    def recolor(self, color: LabelableColor, drawing_style: str | None = None) -> None:
        """Draw this highlight in another colour, and in another drawing style if one is given.

        Its label follows from the colour. The colour it already wears is no
        error: a reader tapping it asked for nothing else.
        """
        self.color = color.value
        if drawing_style is not None:
            self.drawing_style = drawing_style
        self.updated_at = dt_module.datetime.now(UTC)

    def add_tag(self, tag_book_id: BookId) -> None:
        """
        Check that this highlight can take a tag of the given book.

        Tags are owned by the tagging module; the repository stores the
        association, and a highlight knows only the book a tag belongs to.

        Args:
            tag_book_id: ID of the book the tag belongs to

        Raises:
            TagFromAnotherBookError: If the tag belongs to another book
        """
        if tag_book_id != self.book_id:
            raise TagFromAnotherBookError(self.id.value)

    @classmethod
    def create(
        cls,
        user_id: UserId,
        book_id: BookId,
        text: str,
        device_datetime: dt_module.datetime,
        xpoints: XPointRange,
        offsets: CharacterRange,
        chapter_id: ChapterId | None = None,
        color: str | None = None,
        drawing_style: str | None = None,
        koreader_updated_at: dt_module.datetime | None = None,
        koreader_note: str | None = None,
        origin_device_id: str | None = None,
    ) -> Highlight:
        """
        Factory method for creating a new highlight.

        A highlight made without a colour or a drawing style takes the defaults
        here, whichever path made it.

        Args:
            user_id: User who created the highlight
            book_id: Book this highlight belongs to
            text: Highlighted text
            device_datetime: Reader-local wall clock the highlight was made at, no offset
            xpoints: Where the highlight starts and ends in the book
            offsets: The characters the xpoints span in the book's EPUB
            chapter_id: Optional chapter reference
            color: The e-reader's name for the colour, stored as sent
            drawing_style: The e-reader's name for the drawer, stored as sent
            koreader_updated_at: Device-side time of the last edit; None until first edited
            koreader_note: Note attached to the highlight on the e-reader
            origin_device_id: Device the upload batch came from

        Returns:
            New Highlight instance

        Raises:
            ValueError: If text is invalid
        """
        highlight_text = text
        now = dt_module.datetime.now(UTC)

        return cls(
            id=HighlightId.generate(),  # Generate new ID
            user_id=user_id,
            book_id=book_id,
            text=highlight_text,
            chapter_id=chapter_id,
            xpoints=xpoints,
            offsets=offsets,
            color=color or DEFAULT_COLOR,
            drawing_style=drawing_style or DEFAULT_DRAWING_STYLE,
            datetime=device_datetime,
            koreader_updated_at=koreader_updated_at,
            koreader_note=koreader_note,
            origin_device_id=origin_device_id,
            created_at=now,
            updated_at=now,
            deleted_at=None,
            _tag_ids=[],
        )

    @classmethod
    def create_with_id(
        cls,
        id: HighlightId,
        user_id: UserId,
        book_id: BookId,
        text: str,
        device_datetime: dt_module.datetime,
        created_at: dt_module.datetime,
        updated_at: dt_module.datetime,
        xpoints: XPointRange,
        offsets: CharacterRange,
        color: str,
        drawing_style: str,
        chapter_id: ChapterId | None = None,
        deleted_at: dt_module.datetime | None = None,
        removed_from_devices_at: dt_module.datetime | None = None,
        koreader_updated_at: dt_module.datetime | None = None,
        koreader_note: str | None = None,
        origin_device_id: str | None = None,
    ) -> Highlight:
        """
        Factory method for reconstituting highlight from persistence.

        Used by repositories when loading from database.
        """
        return cls(
            id=id,
            user_id=user_id,
            book_id=book_id,
            text=text,
            chapter_id=chapter_id,
            xpoints=xpoints,
            offsets=offsets,
            color=color,
            drawing_style=drawing_style,
            datetime=device_datetime,
            koreader_updated_at=koreader_updated_at,
            koreader_note=koreader_note,
            origin_device_id=origin_device_id,
            created_at=created_at,
            updated_at=updated_at,
            deleted_at=deleted_at,
            removed_from_devices_at=removed_from_devices_at,
            _tag_ids=[],
        )
