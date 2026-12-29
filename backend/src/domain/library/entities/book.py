import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from src.domain.common.entity import Entity
from src.domain.common.exceptions import DomainError, ValidationError
from src.domain.common.value_objects.character_offset import CharacterOffset
from src.domain.common.value_objects.ids import BookId, UserId

# The longest description a reader may save. Metadata read from the EPUB is
# truncated to fit rather than rejected, so that every stored description stays
# editable: the reader edits this same field, and a longer one would fail every
# save with no way to see why.
MAX_DESCRIPTION_LENGTH = 5000
# The widths of the title and authors columns; metadata read from the EPUB is truncated to fit.
MAX_TITLE_LENGTH = 500
MAX_AUTHORS_LENGTH = 500
MIN_RATING = 0.5
MAX_RATING = 5.0
RATING_STEP = 0.5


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
    epub_file: str
    total_characters: CharacterOffset

    # Timestamps
    created_at: datetime
    updated_at: datetime

    # Optional fields
    authors: str | None = None
    ereader_book_id: str | None = None
    isbn: str | None = None
    description: str | None = None
    language: str | None = None
    page_count: int | None = None
    cover_file: str | None = None
    cover_blurhash: str | None = None
    last_viewed: datetime | None = None
    last_synced: datetime | None = None
    # The later of last_viewed and last_synced, which orders the recent-books list.
    last_active: datetime | None = None
    # The counting rule every Character Offset of the book was last computed by;
    # None means the book awaits an offsets recompute.
    offsets_version: int | None = None
    reading_stage: ReadingStage | None = None
    review_at_session_start: bool = False
    rating: float | None = None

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
        self.last_viewed = self.last_active = datetime.now(UTC)

    def mark_as_synced(self) -> None:
        """Record that an e-reader has just sent this book's data.

        Stamped by the server rather than the e-reader: e-reader clocks drift,
        and a wrong one would pin the book to an end of the recent-books list
        with no way to correct it.
        """
        self.last_synced = self.last_active = datetime.now(UTC)

    def set_reading_stage(self, reading_stage: ReadingStage | None) -> None:
        """Set the manual reading stage."""
        self.reading_stage = reading_stage

    def set_description(self, description: str | None) -> None:
        """Set the book's description, treating blank text as no description at all."""
        stripped = description.strip() if description else ""
        if len(stripped) > MAX_DESCRIPTION_LENGTH:
            raise DomainError(f"Book description cannot exceed {MAX_DESCRIPTION_LENGTH} characters")
        self.description = stripped or None

    def set_review_at_session_start(self, enabled: bool) -> None:
        """Switch the review of due flashcards when a reading session starts on or off."""
        self.review_at_session_start = enabled

    def set_rating(self, rating: float | None) -> None:
        """Set the user's rating of the book, or clear it when given None."""
        if rating is not None and not (
            MIN_RATING <= rating <= MAX_RATING and rating % RATING_STEP == 0
        ):
            raise ValidationError("Book rating must be 0.5 to 5 in half steps", "rating", rating)
        self.rating = rating

    # Factory methods
    @classmethod
    def create(
        cls,
        *,
        user_id: UserId,
        title: str,
        total_characters: CharacterOffset,
        offsets_version: int,
        ereader_book_id: str | None = None,
        authors: str | None = None,
        isbn: str | None = None,
        description: str | None = None,
        language: str | None = None,
        page_count: int | None = None,
        cover_blurhash: str | None = None,
        reading_stage: ReadingStage | None = None,
    ) -> "Book":
        """Factory for a new book, naming its EPUB file and, given a blurhash, its cover file."""
        now = datetime.now(UTC)
        return cls(
            id=BookId.generate(),
            user_id=user_id,
            title=title.strip()[:MAX_TITLE_LENGTH],
            ereader_book_id=ereader_book_id,
            authors=authors.strip()[:MAX_AUTHORS_LENGTH] if authors else None,
            isbn=isbn,
            description=description[:MAX_DESCRIPTION_LENGTH] if description else None,
            language=language,
            page_count=page_count,
            epub_file=f"{uuid.uuid4()}.epub",
            cover_file=f"{uuid.uuid4()}.jpg" if cover_blurhash else None,
            cover_blurhash=cover_blurhash,
            created_at=now,
            updated_at=now,
            last_viewed=None,
            last_synced=None,
            last_active=None,
            total_characters=total_characters,
            offsets_version=offsets_version,
            reading_stage=reading_stage,
        )

    @classmethod
    def create_with_id(
        cls,
        *,
        id: BookId,
        user_id: UserId,
        title: str,
        created_at: datetime,
        updated_at: datetime,
        epub_file: str,
        total_characters: CharacterOffset,
        ereader_book_id: str | None = None,
        authors: str | None = None,
        isbn: str | None = None,
        description: str | None = None,
        language: str | None = None,
        page_count: int | None = None,
        cover_file: str | None = None,
        cover_blurhash: str | None = None,
        last_viewed: datetime | None = None,
        last_synced: datetime | None = None,
        last_active: datetime | None = None,
        offsets_version: int | None = None,
        reading_stage: ReadingStage | None = None,
        review_at_session_start: bool = False,
        rating: float | None = None,
    ) -> "Book":
        """Factory for reconstituting book from persistence."""
        return cls(
            id=id,
            user_id=user_id,
            title=title,
            ereader_book_id=ereader_book_id,
            authors=authors,
            isbn=isbn,
            description=description,
            language=language,
            page_count=page_count,
            epub_file=epub_file,
            cover_file=cover_file,
            cover_blurhash=cover_blurhash,
            created_at=created_at,
            updated_at=updated_at,
            last_viewed=last_viewed,
            last_synced=last_synced,
            last_active=last_active,
            total_characters=total_characters,
            offsets_version=offsets_version,
            reading_stage=reading_stage,
            review_at_session_start=review_at_session_start,
            rating=rating,
        )
