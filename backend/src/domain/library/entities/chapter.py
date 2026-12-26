from dataclasses import dataclass
from datetime import UTC, datetime

from src.domain.common.entity import Entity
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects.character_offset import CharacterRange
from src.domain.common.value_objects.ids import BookId, ChapterId


@dataclass(frozen=True)
class TocChapter:
    """A chapter entry parsed from an EPUB Table of Contents.

    parent_index is the position of the parent entry in the same flattened list,
    None for a root: names repeat within a table of contents, positions do not.
    """

    name: str
    chapter_number: int
    start_xpoint: str
    end_xpoint: str | None
    offsets: CharacterRange
    parent_index: int | None


@dataclass
class Chapter(Entity[ChapterId]):
    """
    Chapter entity.

    Represents a chapter in a book's table of contents.
    Supports hierarchical structure via parent_id.
    """

    # Identity
    id: ChapterId
    book_id: BookId

    # Content
    name: str
    chapter_number: int

    # Place in the book's text
    start_xpoint: str
    offsets: CharacterRange

    # Timestamps
    created_at: datetime

    # Optional fields
    parent_id: ChapterId | None = None
    end_xpoint: str | None = None
    starred_at: datetime | None = None

    def __post_init__(self) -> None:
        """Validate invariants."""
        if not self.name or not self.name.strip():
            raise DomainError("Chapter name cannot be empty")

        if self.chapter_number < 1:
            raise DomainError("Chapter number must be at least 1")

    def set_starred(self, starred: bool) -> None:
        """Star or unstar this chapter; one already starred keeps the time it was starred."""
        if not starred:
            self.starred_at = None
        elif self.starred_at is None:
            self.starred_at = datetime.now(UTC)

    @classmethod
    def create_with_id(
        cls,
        *,
        id: ChapterId,
        book_id: BookId,
        name: str,
        chapter_number: int,
        start_xpoint: str,
        offsets: CharacterRange,
        created_at: datetime,
        parent_id: ChapterId | None = None,
        end_xpoint: str | None = None,
        starred_at: datetime | None = None,
    ) -> "Chapter":
        """Factory for reconstituting chapter from persistence."""
        return cls(
            id=id,
            book_id=book_id,
            parent_id=parent_id,
            name=name,
            chapter_number=chapter_number,
            start_xpoint=start_xpoint,
            end_xpoint=end_xpoint,
            offsets=offsets,
            created_at=created_at,
            starred_at=starred_at,
        )
