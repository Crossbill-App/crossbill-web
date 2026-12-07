"""Repository for Bookmark domain entities."""

from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.ids import BookId, BookmarkId, HighlightId, UserId
from src.domain.reading.entities.bookmark import Bookmark
from src.infrastructure.common.repositories import BaseRepository
from src.infrastructure.common.sql import commit_or_rollback
from src.infrastructure.reading.mappers.bookmark_mapper import BookmarkMapper
from src.infrastructure.reading.orm.bookmark_model import Bookmark as BookmarkORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class BookmarkRepository(BaseRepository[Bookmark, BookmarkORM]):
    """Repository for Bookmark domain entities.

    Bookmarks carry no ``user_id`` column, so ownership is enforced through a
    join to the bookmarked highlight (see :meth:`_ownership_filter`).
    ``delete_in_book`` narrows the inherited ``delete`` to one book; ``save`` is
    overridden because bookmarks are immutable.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.mapper = BookmarkMapper()
        super().__init__(db, BookmarkORM, self.mapper)

    def _ownership_filter(self, stmt: Select[Any], user_id: UserId) -> Select[Any]:
        """Scope bookmarks to their owner via the highlight they bookmark."""
        return stmt.join(HighlightORM, BookmarkORM.highlight_id == HighlightORM.id).where(
            HighlightORM.user_id == user_id.value
        )

    async def find_book_id(self, bookmark_id: BookmarkId, user_id: UserId) -> BookId | None:
        """Find the book a user's bookmark is in, which is its highlight's book."""
        stmt = self._ownership_filter(
            select(HighlightORM.book_id).select_from(BookmarkORM), user_id
        ).where(BookmarkORM.id == bookmark_id.value)
        book_id = (await self.db.execute(stmt)).scalar_one_or_none()
        return BookId(book_id) if book_id is not None else None

    async def delete_in_book(
        self, bookmark_id: BookmarkId, book_id: BookId, user_id: UserId
    ) -> bool:
        """Delete a user's bookmark in one book, returning whether a row was removed."""
        highlights_in_book = select(HighlightORM.id).where(HighlightORM.book_id == book_id.value)
        return await self.delete(
            bookmark_id, user_id, BookmarkORM.highlight_id.in_(highlights_in_book)
        )

    async def find_by_highlight(self, highlight_id: HighlightId) -> Bookmark | None:
        """
        Find the bookmark on a highlight.

        Args:
            highlight_id: The highlight ID

        Returns:
            Bookmark entity if found, None otherwise
        """
        stmt = select(BookmarkORM).where(BookmarkORM.highlight_id == highlight_id.value)
        result = await self.db.execute(stmt)
        orm_model = result.scalar_one_or_none()
        return self.mapper.to_domain(orm_model) if orm_model else None

    async def save(self, bookmark: Bookmark) -> Bookmark:
        """
        Save a bookmark entity.

        A highlight takes one bookmark. When a concurrent request bookmarked the
        highlight first, the save answers that bookmark instead of inserting.

        Args:
            bookmark: The bookmark entity to save

        Returns:
            Saved bookmark entity with database-generated values
        """
        if bookmark.id.value == 0:
            # Create new
            orm_model = self.mapper.to_orm(bookmark)
            self.db.add(orm_model)
            try:
                await commit_or_rollback(self.db)
            except IntegrityError:
                existing = await self.find_by_highlight(bookmark.highlight_id)
                if existing is None:
                    raise
                return existing
            await self.db.refresh(orm_model)
            return self.mapper.to_domain(orm_model)
        # Bookmarks are immutable - no update case
        raise ValueError("Bookmarks cannot be updated")
