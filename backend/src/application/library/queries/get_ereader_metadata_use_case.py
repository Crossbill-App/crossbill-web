"""Get ereader metadata use case."""

from dataclasses import dataclass

from src.application.common.ownership import require_book_by_ereader_book_id
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.domain.common.value_objects import UserId


@dataclass
class EreaderMetadata:
    """Lightweight book metadata for ereader operations."""

    book_id: int
    title: str
    authors: str | None
    cover_file: str | None
    cover_blurhash: str | None


class GetEreaderMetadataUseCase:
    """Use case for getting ereader metadata."""

    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
    ) -> None:
        self.book_repository = book_repository

    async def get_metadata_for_ereader(self, ereader_book_id: str, user_id: int) -> EreaderMetadata:
        """
        Get basic book metadata for ereader operations.

        Args:
            ereader_book_id: The book's E-reader Book ID
            user_id: ID of the user

        Returns:
            EreaderMetadata with the book's id, title, authors and cover

        Raises:
            BookNotFoundError: If the user has no book with this E-reader Book ID
        """
        user_id_vo = UserId(user_id)

        book = await require_book_by_ereader_book_id(
            self.book_repository, ereader_book_id, user_id_vo
        )

        return EreaderMetadata(
            book_id=book.id.value,
            title=book.title,
            authors=book.authors,
            cover_file=book.cover_file,
            cover_blurhash=book.cover_blurhash,
        )
