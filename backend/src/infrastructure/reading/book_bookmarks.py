"""A book's bookmarks: those on its highlights, since a bookmark is in the book of its highlight."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.common.queries.refs import BookmarkView
from src.domain.common.value_objects.ids import BookId
from src.infrastructure.reading.orm.bookmark_model import Bookmark as BookmarkORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


async def bookmarks_in_book(db: AsyncSession, book_id: BookId) -> tuple[BookmarkView, ...]:
    """Load the bookmarks on the book's highlights, newest first."""
    stmt = (
        select(
            BookmarkORM.id,
            HighlightORM.book_id,
            BookmarkORM.highlight_id,
            BookmarkORM.created_at,
        )
        .join(HighlightORM, BookmarkORM.highlight_id == HighlightORM.id)
        .where(HighlightORM.book_id == book_id.value)
        .order_by(BookmarkORM.created_at.desc())
    )
    rows = (await db.execute(stmt)).all()
    return tuple(
        BookmarkView(
            id=row.id,
            book_id=row.book_id,
            highlight_id=row.highlight_id,
            created_at=row.created_at,
        )
        for row in rows
    )
