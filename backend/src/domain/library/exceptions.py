"""Library domain exceptions."""

from src.domain.common.exceptions import (
    ConflictError,
    DomainError,
    EntityNotFoundError,
    ValidationError,
)


class CoverNotFoundError(EntityNotFoundError):
    """Raised when a book cover image cannot be found."""

    def __init__(self, filename: str) -> None:
        super().__init__("Cover", filename)


class InvalidEbookError(ValidationError):
    """Invalid ebook file."""

    def __init__(self, reason: str, ebook_type: str = "ebook") -> None:
        super().__init__(
            f"Invalid {ebook_type}: {reason}",
            field="ebook",
        )
        self.reason = reason
        self.ebook_type = ebook_type


class BookAlreadyExistsError(ConflictError):
    """Raised when an uploaded EPUB's book already exists with a file of its own."""

    def __init__(self, ereader_book_id: str) -> None:
        super().__init__(f"A book with E-reader Book ID {ereader_book_id} already has a file")
        self.ereader_book_id = ereader_book_id


class EpubUnavailableError(DomainError):
    """A book's stored EPUB is missing or cannot be read."""


class UnreadableEpubError(EpubUnavailableError):
    """An EPUB whose text cannot be read, so no place in it can be counted."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"Cannot read the EPUB: {reason}")
        self.reason = reason


class StoredEpubMissingError(EpubUnavailableError):
    """Storage does not hold the EPUB a book names: storage has lost data."""

    def __init__(self, filename: str) -> None:
        super().__init__(f"Storage holds no EPUB named {filename!r}")
        self.filename = filename
