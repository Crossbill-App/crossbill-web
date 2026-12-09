"""Repository for highlight label persistence."""

from sqlalchemy import ColumnElement, delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects import BookId, UserId
from src.domain.reading.value_objects.highlight_label import HighlightLabel, LabelableColor
from src.infrastructure.reading.orm.highlight_label_model import HighlightLabel as HighlightLabelORM


def _to_domain(row: HighlightLabelORM) -> HighlightLabel:
    return HighlightLabel(
        book_id=BookId(row.book_id) if row.book_id is not None else None,
        color=row.color,
        label=row.label,
    )


def _in_scope(
    user_id: UserId, book_id: BookId | None, color: LabelableColor
) -> tuple[ColumnElement[bool], ...]:
    """The one row a reader's scope holds for a colour; ``book_id`` ``None`` is the global scope."""
    in_book = (
        HighlightLabelORM.book_id.is_(None)
        if book_id is None
        else HighlightLabelORM.book_id == book_id.value
    )
    return (
        HighlightLabelORM.user_id == user_id.value,
        in_book,
        HighlightLabelORM.color == color.value,
    )


class HighlightLabelRepository:
    """SQLAlchemy implementation of the highlight label repository."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def find_for_book(self, user_id: UserId, book_id: BookId) -> list[HighlightLabel]:
        stmt = select(HighlightLabelORM).where(
            HighlightLabelORM.user_id == user_id.value,
            (HighlightLabelORM.book_id == book_id.value) | HighlightLabelORM.book_id.is_(None),
        )
        return [_to_domain(row) for row in (await self.db.execute(stmt)).scalars()]

    async def set_label(
        self, user_id: UserId, book_id: BookId | None, color: LabelableColor, label: str
    ) -> HighlightLabel:
        stmt = select(HighlightLabelORM).where(*_in_scope(user_id, book_id, color))
        row = (await self.db.execute(stmt)).scalar_one_or_none()
        if row is None:
            row = HighlightLabelORM(
                user_id=user_id.value,
                book_id=book_id.value if book_id else None,
                color=color.value,
                label=label,
            )
            try:
                async with self.db.begin_nested():
                    self.db.add(row)
            except IntegrityError:
                # A concurrent request named the colour between our select and insert.
                row = (await self.db.execute(stmt)).scalar_one()
        row.label = label
        await self.db.commit()
        await self.db.refresh(row)
        return _to_domain(row)

    async def clear_label(
        self, user_id: UserId, book_id: BookId | None, color: LabelableColor
    ) -> None:
        await self.db.execute(delete(HighlightLabelORM).where(*_in_scope(user_id, book_id, color)))
        await self.db.commit()
