"""Query adapter for a book's bookmark list.

Bookmarks carry no ``user_id`` column, so ownership runs through the book. Two
selects answer the two questions the view asks -- does this user own the book,
and what is pinned in it.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.common.queries.refs import BookmarkView
from src.domain.common.value_objects.ids import BookId, UserId
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.book_bookmarks import bookmarks_in_book


class BookmarkQuery:
    """Serves the bookmark list from the bookmarked highlights of the owned book."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_for_book(
        self, book_id: BookId, user_id: UserId
    ) -> tuple[BookmarkView, ...] | None:
        """Return the book's bookmarks newest first, or ``None`` if the user has no such book."""
        if not await self._owns_book(book_id, user_id):
            return None
        return await bookmarks_in_book(self.db, book_id)

    async def _owns_book(self, book_id: BookId, user_id: UserId) -> bool:
        """Report whether the book exists and belongs to the user."""
        stmt = select(BookORM.id).where(
            BookORM.id == book_id.value,
            BookORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).first() is not None
