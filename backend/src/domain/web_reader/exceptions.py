"""Web reader domain exceptions."""

from src.domain.common.exceptions import DomainError, EntityNotFoundError
from src.domain.common.value_objects import XPointRange


class PublicationResourceNotFoundError(EntityNotFoundError):
    """Raised when a publication does not contain the requested file."""

    def __init__(self, path: str) -> None:
        super().__init__("Publication resource", path)


class RangeNotInBookError(EntityNotFoundError):
    """Raised when a range's start names no place in the book's EPUB."""

    def __init__(self, xpoints: XPointRange) -> None:
        super().__init__("Range", f"{xpoints.start.to_string()} - {xpoints.end.to_string()}")


class UnplaceableLocatorError(DomainError):
    """Raised when the book's EPUB does not hold the place the Web Reader's Locator names.

    The writer's own problem rather than the book's: a Locator from a different
    edition, or one placed with too little confidence for what it is stored as.
    """


class PublicationIndexUnavailableError(DomainError):
    """Raised when a book's index cannot be read back after being derived.

    Deriving an index stores it best-effort, so a failed write leaves a book
    that exists but has nothing to serve from -- a server fault, not a 404.
    """

    def __init__(self, book_id: int) -> None:
        super().__init__(f"No publication index could be stored for book {book_id}")
