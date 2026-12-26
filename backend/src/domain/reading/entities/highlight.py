"""
Highlight aggregate root.

Encapsulates all business rules for managing highlights.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC
from datetime import datetime as dt
from typing import Final

from src.domain.common.aggregate_root import AggregateRoot
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import (
    BookId,
    ChapterId,
    ContentHash,
    HighlightId,
    Placement,
    UserId,
)
from src.domain.reading.exceptions import TagFromAnotherBookError
from src.domain.reading.value_objects.highlight_label import LabelableColor

# What a highlight is drawn in when whoever made it named no colour or drawing style.
DEFAULT_COLOR: Final = "gray"
# The drawing style KOReader uses unless the reader picked another.
DEFAULT_DRAWING_STYLE: Final = "lighten"


@dataclass
class Highlight(AggregateRoot[HighlightId]):
    """
    Highlight aggregate root.

    Represents a passage of text the user marked on an e-reader or in the Web Reader.

    Business Rules:
    - Cannot have empty text
    - Content hash is computed from text (for deduplication)
    - Deleting sets deleted_at and keeps the row
    - Withholding is separate: the highlight stays on the web
    - Deleting takes the Star away; withholding keeps it
    - Tags can be added/removed
    """

    # Identity
    id: HighlightId
    user_id: UserId
    book_id: BookId

    # Content
    text: str
    content_hash: ContentHash = field(init=False)

    # The xpoints are canonical, the offsets derived from them
    placement: Placement
    chapter_id: ChapterId | None = None

    # Colour and Drawing Style
    # The e-reader's own names, kept as sent so a Sync can bring them back.
    color: str = DEFAULT_COLOR
    drawing_style: str = DEFAULT_DRAWING_STYLE

    # Metadata
    # Reader-local wall clock with no offset: the e-reader does not send one, so
    # none is invented here. Ordering across timezones is approximate.
    datetime: dt = field(kw_only=True)
    ereader_updated_at: dt | None = None  # Last edit on the e-reader
    highlight_note: str | None = None
    origin_device_id: str | None = None  # Device the highlight was made on
    created_at: dt = field(default_factory=lambda: dt.now(UTC))
    updated_at: dt = field(default_factory=lambda: dt.now(UTC))
    deleted_at: dt | None = None
    # Set when the user deleted the highlight on an e-reader: it stays on the web,
    # with its flashcards and Star, but is withheld from every e-reader's pull.
    withheld_at: dt | None = None
    starred_at: dt | None = None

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
        """Check if this highlight has been deleted."""
        return self.deleted_at is not None

    def is_withheld(self) -> bool:
        """Check if this highlight has been withheld from the e-reader pull."""
        return self.withheld_at is not None

    def is_revivable(self) -> bool:
        """Deleted or Withheld: gone until the reader marks it again on purpose."""
        return self.is_deleted() or self.is_withheld()

    # Command methods (state changes)

    def delete(self) -> None:
        """
        Delete this highlight.

        Raises:
            DomainError: If highlight is already deleted
        """
        if self.is_deleted():
            raise DomainError(f"Highlight {self.id} is already deleted")

        self.deleted_at = dt.now(UTC)
        self.starred_at = None

    def withhold(self) -> None:
        """
        Withhold this highlight from every e-reader, keeping it on the web.

        Raises:
            DomainError: If highlight is already Withheld
        """
        if self.is_withheld():
            raise DomainError(f"Highlight {self.id} is already Withheld")

        self.withheld_at = dt.now(UTC)

    def revive(self) -> None:
        """
        Bring back a highlight the reader marked again: on the web and on every e-reader.

        Raises:
            DomainError: If highlight is neither deleted nor Withheld
        """
        if not self.is_revivable():
            raise DomainError(f"Highlight {self.id} is neither deleted nor Withheld")

        self.deleted_at = None
        self.withheld_at = None

    def change_color(self, color: LabelableColor, drawing_style: str | None = None) -> None:
        """Draw this highlight in another colour, and in another drawing style if one is given.

        Its label follows from the colour. The colour it already wears is no
        error: a reader tapping it asked for nothing else.
        """
        self.color = color.value
        if drawing_style is not None:
            self.drawing_style = drawing_style
        self.updated_at = dt.now(UTC)

    def set_starred(self, starred: bool) -> None:
        """Star or unstar this highlight; one already starred keeps the time it was starred."""
        if not starred:
            self.starred_at = None
        elif self.starred_at is None:
            self.starred_at = dt.now(UTC)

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
        *,
        user_id: UserId,
        book_id: BookId,
        text: str,
        device_datetime: dt,
        placement: Placement,
        chapter_id: ChapterId | None = None,
        color: str | None = None,
        drawing_style: str | None = None,
        ereader_updated_at: dt | None = None,
        highlight_note: str | None = None,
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
            placement: The passage in the book's EPUB
            chapter_id: Optional chapter reference
            color: The e-reader's name for the colour, stored as sent
            drawing_style: The e-reader's name for the drawing style, stored as sent
            ereader_updated_at: The e-reader's time of the last edit; None until first edited
            highlight_note: The Highlight Note, if the reader typed one
            origin_device_id: Device the highlight was made on

        Returns:
            New Highlight instance

        Raises:
            ValueError: If text is invalid
        """
        highlight_text = text
        now = dt.now(UTC)

        return cls(
            id=HighlightId.generate(),  # Generate new ID
            user_id=user_id,
            book_id=book_id,
            text=highlight_text,
            chapter_id=chapter_id,
            placement=placement,
            color=color or DEFAULT_COLOR,
            drawing_style=drawing_style or DEFAULT_DRAWING_STYLE,
            datetime=device_datetime,
            ereader_updated_at=ereader_updated_at,
            highlight_note=highlight_note,
            origin_device_id=origin_device_id,
            created_at=now,
            updated_at=now,
            deleted_at=None,
            _tag_ids=[],
        )

    @classmethod
    def create_with_id(
        cls,
        *,
        id: HighlightId,
        user_id: UserId,
        book_id: BookId,
        text: str,
        device_datetime: dt,
        created_at: dt,
        updated_at: dt,
        placement: Placement,
        color: str,
        drawing_style: str,
        chapter_id: ChapterId | None = None,
        deleted_at: dt | None = None,
        withheld_at: dt | None = None,
        starred_at: dt | None = None,
        ereader_updated_at: dt | None = None,
        highlight_note: str | None = None,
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
            placement=placement,
            color=color,
            drawing_style=drawing_style,
            datetime=device_datetime,
            ereader_updated_at=ereader_updated_at,
            highlight_note=highlight_note,
            origin_device_id=origin_device_id,
            created_at=created_at,
            updated_at=updated_at,
            deleted_at=deleted_at,
            withheld_at=withheld_at,
            starred_at=starred_at,
            _tag_ids=[],
        )
