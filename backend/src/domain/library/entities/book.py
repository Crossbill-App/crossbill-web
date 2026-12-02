import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from src.domain.common.entity import Entity
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects.character_offset import CharacterOffset
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.common.value_objects.position import Position

# The longest blurb a reader may save. Imported metadata is truncated to fit
# rather than rejected, so that every stored blurb stays editable: the reader
# edits this same field, and a longer one would fail every save with no way to
# see why.
MAX_DESCRIPTION_LENGTH = 5000
# The widths of the title and author columns; imported metadata is truncated to fit.
MAX_TITLE_LENGTH = 500
MAX_AUTHOR_LENGTH = 500


class ReadingStage(StrEnum):
    """Manual, user-set stage of engagement with a book."""

    TO_READ = "to_read"
    SKIMMING = "skimming"
    READING = "reading"
    FINISHED = "finished"
    REFLECTED = "reflected"
    DID_NOT_FINISH = "did_not_finish"


@dataclass
class Book(Entity[BookId]):
    """
    Book aggregate root.

    Represents a book in a user's library.
    """

    # Identity
    id: BookId
    user_id: UserId

    # Essential metadata
    title: str

    # Timestamps
    created_at: datetime
    updated_at: datetime

    # Optional fields
    author: str | None = None
    client_book_id: str | None = None  # From KOReader for deduplication
    isbn: str | None = None
    description: str | None = None
    language: str | None = None
    page_count: int | None = None
    ebook_file: str | None = None
    file_type: str | None = None
    cover_file: str | None = None
    cover_blurhash: str | None = None
    last_viewed: datetime | None = None
    last_synced: datetime | None = None
    end_position: Position | None = None
    total_characters: CharacterOffset | None = None
    # The counting rule every Character Offset of the book was last computed by.
    offsets_version: int | None = None
    reading_stage: ReadingStage | None = None
    review_at_session_start: bool = False

    def __post_init__(self) -> None:
        """Validate invariants."""
        if not self.title or not self.title.strip():
            raise DomainError("Book title cannot be empty")

        if self.page_count is not None and self.page_count < 0:
            raise DomainError("Page count cannot be negative")

    # Query methods
    def has_been_viewed(self) -> bool:
        """Check if book has been viewed."""
        return self.last_viewed is not None

    # Command methods
    def mark_as_viewed(self) -> None:
        """Update last viewed timestamp to now."""
        self.last_viewed = datetime.now(UTC)

    def mark_as_synced(self) -> None:
        """Record that a device has just sent this book's data.

        Stamped by the server rather than the device: e-reader clocks drift,
        and a wrong one would pin the book to an end of the recent-books list
        with no way to correct it.
        """
        self.last_synced = datetime.now(UTC)

    def update_end_position(self, position: Position) -> None:
        """Update the book's end position (total document length)."""
        self.end_position = position

    def update_total_characters(self, total_characters: CharacterOffset, rule_version: int) -> None:
        """Update the number of characters in the book's text and the rule that counted it."""
        self.total_characters = total_characters
        self.offsets_version = rule_version

    def set_file(self, file_type: str) -> str:
        """Set ebook file reference, generating a UUID filename on first upload.

        Returns the filename (existing or newly generated).
        """
        if file_type != "epub":
            raise DomainError(f"Invalid file type: {file_type}")
        if self.ebook_file is not None:
            self.file_type = file_type
            return self.ebook_file
        self.ebook_file = f"{uuid.uuid4()}.{file_type}"
        self.file_type = file_type
        return self.ebook_file

    def detach_file(self) -> None:
        """Forget the ebook file and the length derived from it."""
        self.ebook_file = None
        self.file_type = None
        self.end_position = None
        self.total_characters = None
        self.offsets_version = None

    def set_cover_file(self) -> str:
        """Set cover file reference, generating a UUID filename on first upload.

        Returns the filename (existing or newly generated).
        """
        if self.cover_file is not None:
            return self.cover_file
        self.cover_file = f"{uuid.uuid4()}.jpg"
        return self.cover_file

    def set_cover_blurhash(self, blurhash: str) -> None:
        """Set the blurhash string for the cover image."""
        self.cover_blurhash = blurhash

    def clear_cover(self) -> None:
        """Forget the cover image and its blurhash."""
        self.cover_file = None
        self.cover_blurhash = None

    def set_reading_stage(self, reading_stage: ReadingStage | None) -> None:
        """Set the manual reading stage."""
        self.reading_stage = reading_stage

    def set_description(self, description: str | None) -> None:
        """Set the book's blurb, treating blank text as no blurb at all."""
        stripped = description.strip() if description else ""
        if len(stripped) > MAX_DESCRIPTION_LENGTH:
            raise DomainError(f"Book blurb cannot exceed {MAX_DESCRIPTION_LENGTH} characters")
        self.description = stripped or None

    def set_review_at_session_start(self, enabled: bool) -> None:
        """Switch the review of due flashcards when a reading session starts on or off."""
        self.review_at_session_start = enabled

    # Factory methods
    @classmethod
    def create(
        cls,
        user_id: UserId,
        title: str,
        client_book_id: str | None = None,
        author: str | None = None,
        isbn: str | None = None,
        description: str | None = None,
        language: str | None = None,
        page_count: int | None = None,
        ebook_file: str | None = None,
        file_type: str | None = None,
        cover_file: str | None = None,
        cover_blurhash: str | None = None,
        end_position: Position | None = None,
        reading_stage: ReadingStage | None = None,
    ) -> "Book":
        """Factory for creating new book."""
        now = datetime.now(UTC)
        return cls(
            id=BookId.generate(),
            user_id=user_id,
            title=title.strip()[:MAX_TITLE_LENGTH],
            client_book_id=client_book_id,
            author=author.strip()[:MAX_AUTHOR_LENGTH] if author else None,
            isbn=isbn,
            description=description[:MAX_DESCRIPTION_LENGTH] if description else None,
            language=language,
            page_count=page_count,
            ebook_file=ebook_file,
            file_type=file_type,
            cover_file=cover_file,
            cover_blurhash=cover_blurhash,
            created_at=now,
            updated_at=now,
            last_viewed=None,
            last_synced=None,
            end_position=end_position,
            reading_stage=reading_stage,
        )

    @classmethod
    def create_with_id(
        cls,
        id: BookId,
        user_id: UserId,
        title: str,
        created_at: datetime,
        updated_at: datetime,
        client_book_id: str | None = None,
        author: str | None = None,
        isbn: str | None = None,
        description: str | None = None,
        language: str | None = None,
        page_count: int | None = None,
        ebook_file: str | None = None,
        file_type: str | None = None,
        cover_file: str | None = None,
        cover_blurhash: str | None = None,
        last_viewed: datetime | None = None,
        last_synced: datetime | None = None,
        end_position: Position | None = None,
        total_characters: CharacterOffset | None = None,
        offsets_version: int | None = None,
        reading_stage: ReadingStage | None = None,
        review_at_session_start: bool = False,
    ) -> "Book":
        """Factory for reconstituting book from persistence."""
        return cls(
            id=id,
            user_id=user_id,
            title=title,
            client_book_id=client_book_id,
            author=author,
            isbn=isbn,
            description=description,
            language=language,
            page_count=page_count,
            ebook_file=ebook_file,
            file_type=file_type,
            cover_file=cover_file,
            cover_blurhash=cover_blurhash,
            created_at=created_at,
            updated_at=updated_at,
            last_viewed=last_viewed,
            last_synced=last_synced,
            end_position=end_position,
            total_characters=total_characters,
            offsets_version=offsets_version,
            reading_stage=reading_stage,
            review_at_session_start=review_at_session_start,
        )
