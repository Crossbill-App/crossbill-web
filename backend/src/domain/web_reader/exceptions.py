"""Web reader domain exceptions."""

from src.domain.common.exceptions import DomainError, EntityNotFoundError


class PublicationResourceNotFoundError(EntityNotFoundError):
    """Raised when a publication does not contain the requested file."""

    def __init__(self, path: str) -> None:
        super().__init__("Publication resource", path)


class UnplaceableLocatorError(DomainError):
    """Raised when the book's EPUB does not hold the place the Web Reader's Locator names.

    The writer's own problem rather than the book's: a Locator from a different
    edition, one matched too weakly for what it is stored as, or a selection that
    covers no text.
    """


class OvertakenReadingPositionError(DomainError):
    """Raised when a Reading Position write was overtaken by another whose position
    was then removed, so neither is left to answer with."""


class PublicationIndexUnavailableError(DomainError):
    """Raised when a book's index cannot be read back after being derived.

    Deriving an index stores it best-effort, so a failed write leaves a book
    that exists but has nothing to serve from -- a server fault, not a 404.
    """

    def __init__(self, book_id: int) -> None:
        super().__init__(f"No publication index could be stored for book {book_id}")
