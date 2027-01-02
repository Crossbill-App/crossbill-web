"""The Book lock as a lock on the book's row."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.ids import BookId, UserId
from src.infrastructure.library.orm.book_model import Book as BookORM


class BookRowLock:
    """Locks the book's row ``FOR NO KEY UPDATE``, which conflicts with another such lock
    but not with the key-share lock a row referencing the book takes on insert."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def lock(self, book_id: BookId, user_id: UserId) -> bool:
        held = await self.db.scalar(
            select(BookORM.id)
            .where(BookORM.id == book_id.value, BookORM.user_id == user_id.value)
            .with_for_update(key_share=True)
        )
        return held is not None
