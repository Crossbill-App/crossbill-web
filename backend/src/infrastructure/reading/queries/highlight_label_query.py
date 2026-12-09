"""Query adapter for the highlight-label lists."""

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.queries.highlight_labels import (
    BookHighlightLabelView,
    GlobalHighlightLabelView,
)
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.value_objects.highlight_label import LabelableColor, display_color_for
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.orm.highlight_label_model import HighlightLabel as HighlightLabelORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM

_COLOR_ORDER = {color.value: position for position, color in enumerate(LabelableColor)}


class HighlightLabelQuery:
    """Serves both highlight-label lists."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def list_for_book(
        self, book_id: BookId, user_id: UserId
    ) -> tuple[BookHighlightLabelView, ...] | None:
        """Return the colours in use in a book, or ``None`` if the user has no such book.

        The labelable colours come first, in their own order, then any other
        colour an e-reader sent, by name.
        """
        if not await self._owns_book(book_id, user_id):
            return None

        counts = await self._count_live_highlights_by_color(book_id, user_id)
        book_labels = await self._labels(user_id, HighlightLabelORM.book_id == book_id.value)
        global_labels = await self._labels(user_id, HighlightLabelORM.book_id.is_(None))
        in_order = sorted(
            counts, key=lambda color: (_COLOR_ORDER.get(color, len(_COLOR_ORDER)), color)
        )
        return tuple(
            BookHighlightLabelView(
                color=color,
                display_color=display_color_for(color),
                label=book_labels.get(color),
                global_label=global_labels.get(color),
                highlight_count=counts[color],
            )
            for color in in_order
        )

    async def list_global(self, user_id: UserId) -> tuple[GlobalHighlightLabelView, ...]:
        """Return every labelable colour with the user's global label for it."""
        labels = await self._labels(user_id, HighlightLabelORM.book_id.is_(None))
        return tuple(
            GlobalHighlightLabelView(
                color=color.value,
                display_color=display_color_for(color),
                label=labels.get(color),
            )
            for color in LabelableColor
        )

    async def _owns_book(self, book_id: BookId, user_id: UserId) -> bool:
        """Report whether the book exists and belongs to the user."""
        stmt = select(BookORM.id).where(
            BookORM.id == book_id.value,
            BookORM.user_id == user_id.value,
        )
        return (await self.db.execute(stmt)).first() is not None

    async def _labels(self, user_id: UserId, in_scope: ColumnElement[bool]) -> dict[str, str]:
        """One scope's labels of the user, by colour."""
        stmt = select(HighlightLabelORM.color, HighlightLabelORM.label).where(
            HighlightLabelORM.user_id == user_id.value, in_scope
        )
        return dict((await self.db.execute(stmt)).tuples().all())

    async def _count_live_highlights_by_color(
        self, book_id: BookId, user_id: UserId
    ) -> dict[str, int]:
        stmt = (
            select(HighlightORM.color, func.count(HighlightORM.id))
            .where(
                HighlightORM.book_id == book_id.value,
                HighlightORM.user_id == user_id.value,
                HighlightORM.deleted_at.is_(None),
            )
            .group_by(HighlightORM.color)
        )
        return dict((await self.db.execute(stmt)).tuples().all())
