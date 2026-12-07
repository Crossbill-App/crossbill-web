"""Repository for BookReflection domain entities."""

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import BookId, UserId
from src.domain.reflection.entities.book_reflection import BookReflection
from src.domain.reflection.exceptions import BookReflectionNotFoundError
from src.infrastructure.reflection.mappers.book_reflection_mapper import (
    BookReflectionMapper,
    NoteRole,
)
from src.infrastructure.reflection.orm.associations import book_reflection_notes
from src.infrastructure.reflection.orm.book_reflection_model import (
    BookReflection as BookReflectionORM,
)


class BookReflectionRepository:
    """Repository for BookReflection domain entities.

    A reflection's answers and linked notes are its rows in ``book_reflection_notes``.
    """

    def __init__(self, db: AsyncSession) -> None:
        self.db = db
        self.mapper = BookReflectionMapper()

    async def find_by_book_id(self, book_id: BookId, user_id: UserId) -> BookReflection | None:
        stmt = select(BookReflectionORM).where(
            BookReflectionORM.book_id == book_id.value,
            BookReflectionORM.user_id == user_id.value,
        )
        result = await self.db.execute(stmt)
        orm_model = result.scalar_one_or_none()
        if orm_model is None:
            return None
        return self.mapper.to_domain(orm_model, await self._note_roles(orm_model.id))

    async def save(self, reflection: BookReflection) -> BookReflection:
        if reflection.id.value == 0:
            orm_model = self.mapper.to_orm(reflection)
            self.db.add(orm_model)
            await self.db.flush()
        else:
            orm_model = await self.db.get(BookReflectionORM, reflection.id.value)
            if not orm_model:
                raise BookReflectionNotFoundError(reflection.id.value)
            self.mapper.to_orm(reflection, orm_model)
        await self._sync_note_roles(orm_model, reflection)
        await self.db.commit()
        await self.db.refresh(orm_model)
        return self.mapper.to_domain(orm_model, await self._note_roles(orm_model.id))

    async def _note_roles(self, reflection_id: int) -> list[NoteRole]:
        stmt = (
            select(book_reflection_notes.c.note_id, book_reflection_notes.c.question)
            .where(book_reflection_notes.c.book_reflection_id == reflection_id)
            .order_by(book_reflection_notes.c.created_at, book_reflection_notes.c.note_id)
        )
        result = await self.db.execute(stmt)
        return [(note_id, question) for note_id, question in result.tuples()]

    async def _sync_note_roles(
        self, orm_model: BookReflectionORM, reflection: BookReflection
    ) -> None:
        """Rewrite the rows whose role changed, deleting first so two answers can swap notes."""
        existing = set(await self._note_roles(orm_model.id))
        wanted = self.mapper.to_note_roles(reflection)
        if existing == wanted:
            return
        stale_note_ids = [note_id for note_id, _ in existing - wanted]
        if stale_note_ids:
            await self.db.execute(
                delete(book_reflection_notes).where(
                    book_reflection_notes.c.book_reflection_id == orm_model.id,
                    book_reflection_notes.c.note_id.in_(stale_note_ids),
                )
            )
        added = wanted - existing
        if added:
            await self.db.execute(
                insert(book_reflection_notes),
                [
                    {"book_reflection_id": orm_model.id, "note_id": note_id, "question": question}
                    for note_id, question in added
                ],
            )
        orm_model.updated_at = func.now()
