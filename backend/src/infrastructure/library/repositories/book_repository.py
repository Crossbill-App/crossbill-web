from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.library.entities.book import Book
from src.domain.library.exceptions import BookAlreadyExistsError
from src.infrastructure.common.sql import commit_or_rollback
from src.infrastructure.library.mappers.book_mapper import BookMapper
from src.infrastructure.library.orm.book_model import Book as BookORM


class BookRepository:
    """Domain-centric repository for Book persistence."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.mapper = BookMapper()

    async def find_by_ereader_book_id(self, ereader_book_id: str, user_id: UserId) -> Book | None:
        """
        Find book by its E-reader Book ID.

        Used by a Push to find the book it belongs to.
        """
        stmt = (
            select(BookORM)
            .where(BookORM.ereader_book_id == ereader_book_id)
            .where(BookORM.user_id == user_id.value)
        )
        result = await self.db.execute(stmt)
        orm_model = result.scalar_one_or_none()

        if not orm_model:
            return None

        return self.mapper.to_domain(orm_model)

    async def find_by_id(self, book_id: BookId, user_id: UserId) -> Book | None:
        """Find book by ID with user ownership check."""
        stmt = (
            select(BookORM)
            .where(BookORM.id == book_id.value)
            .where(BookORM.user_id == user_id.value)
        )
        result = await self.db.execute(stmt)
        orm_model = result.scalar_one_or_none()

        if not orm_model:
            return None

        return self.mapper.to_domain(orm_model)

    async def save(self, book: Book) -> Book:
        """Persist book to database."""
        if book.id.value == 0:
            orm_model = self.mapper.to_orm(book)
            self.db.add(orm_model)
            try:
                await commit_or_rollback(self.db)
            except IntegrityError as e:
                if book.ereader_book_id and "ereader_book_id" in str(e.orig):
                    raise BookAlreadyExistsError(book.ereader_book_id) from e
                raise
            await self.db.refresh(orm_model)
            return self.mapper.to_domain(orm_model)
        # Update existing
        stmt = select(BookORM).where(BookORM.id == book.id.value)
        result = await self.db.execute(stmt)
        existing_orm = result.scalar_one()
        self.mapper.to_orm(book, existing_orm)
        await commit_or_rollback(self.db)
        await self.db.refresh(existing_orm)
        return self.mapper.to_domain(existing_orm)

    async def delete(self, book: Book) -> None:
        """
        Hard delete a book from the database.

        Cascading deletes are handled by database-level ON DELETE CASCADE
        constraints on foreign keys.
        """
        # Locked first: the delete reaches the book's row after its chapters, and a writer
        # that holds the book and then needs a chapter would deadlock with it.
        stmt = select(BookORM).where(BookORM.id == book.id.value).with_for_update()
        result = await self.db.execute(stmt)
        book_orm = result.scalar_one()
        await self.db.delete(book_orm)
        await self.db.commit()
