"""Use case for deleting bookmarks."""

import structlog

from src.application.common.ownership import require_book
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.reading.protocols.bookmark_repository import BookmarkRepositoryProtocol
from src.domain.common.value_objects.ids import BookId, BookmarkId, UserId
from src.domain.reading.exceptions import BookmarkNotFoundError

logger = structlog.get_logger(__name__)


class DeleteBookmarkUseCase:
    def __init__(
        self,
        book_repository: BookRepositoryProtocol,
        bookmark_repository: BookmarkRepositoryProtocol,
    ) -> None:
        self.book_repository = book_repository
        self.bookmark_repository = bookmark_repository

    async def delete_bookmark(self, book_id: int, bookmark_id: int, user_id: int) -> None:
        """
        Delete a bookmark from a book.

        Deleting a bookmark that does not exist succeeds, so a repeated delete
        is not an error.

        Args:
            book_id: ID of the book the bookmark is in
            bookmark_id: ID of the bookmark to delete
            user_id: ID of the user

        Raises:
            BookNotFoundError: If book is not found
            BookmarkNotFoundError: If the bookmark is in another book
        """
        # Convert to value objects
        book_id_vo = BookId(book_id)
        bookmark_id_vo = BookmarkId(bookmark_id)
        user_id_vo = UserId(user_id)

        # Validate book exists and belongs to user
        await require_book(self.book_repository, book_id_vo, user_id_vo)

        bookmark_book_id = await self.bookmark_repository.find_book_id(bookmark_id_vo, user_id_vo)
        if bookmark_book_id is None:
            logger.info(
                "bookmark_not_found_for_deletion",
                bookmark_id=bookmark_id,
                book_id=book_id,
            )
            return

        if bookmark_book_id != book_id_vo:
            raise BookmarkNotFoundError(bookmark_id)

        await self.bookmark_repository.delete(bookmark_id_vo, user_id_vo)
        logger.info("deleted_bookmark", bookmark_id=bookmark_id, book_id=book_id)
