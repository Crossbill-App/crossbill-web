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


class EbookFileNotFoundError(EntityNotFoundError):
    """Raised when a book exists but no ebook file is stored for it."""

    def __init__(self, book_id: int) -> None:
        super().__init__("Ebook file for book", book_id)


class XPointNavigationError(ValidationError):
    """Could not navigate to xpoint location in EPUB."""

    def __init__(self, xpoint: str, reason: str) -> None:
        super().__init__(
            f"Cannot navigate to xpoint '{xpoint}': {reason}",
            field="xpoint",
            value=xpoint,
        )
        self.xpoint = xpoint
        self.reason = reason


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

    def __init__(self, client_book_id: str) -> None:
        super().__init__(f"A book with client id {client_book_id} already has a file")
        self.client_book_id = client_book_id


class UnreadableEpubError(DomainError):
    """An EPUB whose text cannot be read, so no place in it can be counted."""

    def __init__(self, reason: str) -> None:
        super().__init__(f"Cannot read the EPUB: {reason}")
        self.reason = reason
