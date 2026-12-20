from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status

from src.application.reading.commands.bookmarks.create_bookmark_use_case import (
    CreateBookmarkUseCase,
)
from src.application.reading.commands.bookmarks.delete_bookmark_use_case import (
    DeleteBookmarkUseCase,
)
from src.application.reading.queries.get_bookmarks_use_case import (
    GetBookmarksUseCase,
)
from src.core import container
from src.domain.identity import User
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.schemas import CollectionResponse
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.reading.schemas import Bookmark, BookmarkCreateRequest

router = APIRouter(prefix="/books", tags=["bookmarks"])


@router.post(
    "/{book_id}/bookmarks",
    response_model=Bookmark,
    status_code=status.HTTP_201_CREATED,
)
async def create_bookmark(
    book_id: int,
    request: BookmarkCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: CreateBookmarkUseCase = Depends(
        inject_use_case(container.reading.create_bookmark_use_case)
    ),
) -> Bookmark:
    """
    Create a bookmark for a highlight in a book.

    A bookmark saves the highlight into the book's index so the user can jump
    back to it. Bookmarks say nothing about reading progress.

    \f
    Args:
        book_id: ID of the book
        request: Request containing the highlight_id to bookmark
        use_case: CreateBookmarkUseCase injected via dependency container

    Returns:
        The created Bookmark, or the existing one if the highlight is already
        bookmarked

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
        HighlightNotFoundError: If the highlight is not found or is in another
            book (answers 404)
    """
    bookmark = await use_case.create_bookmark(book_id, request.highlight_id, current_user.id.value)

    return Bookmark(
        id=bookmark.id.value,
        book_id=book_id,
        highlight_id=bookmark.highlight_id.value,
        created_at=bookmark.created_at,
    )


@router.delete(
    "/{book_id}/bookmarks/{bookmark_id}",
    status_code=status.HTTP_200_OK,
)
async def delete_bookmark(
    book_id: int,
    bookmark_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: DeleteBookmarkUseCase = Depends(
        inject_use_case(container.reading.delete_bookmark_use_case)
    ),
) -> None:
    """
    Delete a bookmark from a book.

    This operation is idempotent - calling it on a non-existent bookmark
    will succeed and return 200 without error. A bookmark that is in another
    book is not deleted and answers 404.

    \f
    Args:
        book_id: ID of the book
        bookmark_id: ID of the bookmark to delete
        use_case: DeleteBookmarkUseCase injected via dependency container

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
        BookmarkNotFoundError: If the bookmark is in another book (answers 404)
    """
    await use_case.delete_bookmark(book_id, bookmark_id, current_user.id.value)


@router.get(
    "/{book_id}/bookmarks",
    response_model=CollectionResponse[Bookmark],
    status_code=status.HTTP_200_OK,
)
async def get_bookmarks(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetBookmarksUseCase = Depends(
        inject_use_case(container.reading.get_bookmarks_use_case)
    ),
) -> CollectionResponse[Bookmark]:
    """
    Get all bookmarks for a book.

    Returns all bookmarks ordered by creation date (newest first).

    \f
    Args:
        book_id: ID of the book
        use_case: GetBookmarksUseCase injected via dependency container

    Returns:
        List of bookmarks for the book

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    bookmarks = await use_case.get_bookmarks_by_book(book_id, current_user.id.value)

    bookmark_schemas = [
        Bookmark(
            id=b.id,
            book_id=b.book_id,
            highlight_id=b.highlight_id,
            created_at=b.created_at,
        )
        for b in bookmarks
    ]
    return CollectionResponse[Bookmark](items=bookmark_schemas)
