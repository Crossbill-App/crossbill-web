"""Query adapter reading the locators stored on a book's highlights."""

from typing import Any

from sqlalchemy import Row, Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator
from src.application.web_reader.queries.highlight_locators import HighlightLocatorView
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class HighlightLocatorQuery:
    """Reads locator columns and nothing else -- no EPUB, no parser, no derivation."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def locators_for_book(
        self, book_id: BookId, user_id: UserId
    ) -> list[HighlightLocatorView] | None:
        """Return each live highlight's stored locator in id order, or ``None`` if no such book."""
        result = await self.db.execute(_locator_rows(book_id, user_id))
        rows = result.all()
        if not rows:
            return None
        # A book with no live highlights still answers one row, whose highlight
        # columns are the outer join's nulls.
        return [_locator_view(row) for row in rows if row.id is not None]

    async def locator_for_highlight(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightLocatorView | None:
        """Return one highlight's stored locator, or ``None`` if the user has no live one."""
        result = await self.db.execute(_highlight_locator_row(highlight_id, user_id))
        row = result.one_or_none()
        return _locator_view(row) if row is not None else None


def _locator_view(row: Row[Any]) -> HighlightLocatorView:
    return HighlightLocatorView(
        highlight_id=row.id,
        locator=Locator.from_dict(row.locator) if row.locator else None,
    )


# `Select[Any]`, not the named columns: a Row's attributes are `Any` whichever is
# declared, and naming them would claim the two the outer join can null are not.
def _locator_rows(book_id: BookId, user_id: UserId) -> Select[Any]:
    # The book is the driving table so that a book with no highlights still
    # yields a row: an empty result is the only signal for "no such book", and a
    # book with nothing in it must not be answered with a 404.
    return (
        select(HighlightORM.id, HighlightORM.locator)
        .select_from(BookORM)
        .outerjoin(
            HighlightORM,
            and_(
                HighlightORM.book_id == BookORM.id,
                HighlightORM.user_id == user_id.value,
                HighlightORM.deleted_at.is_(None),
            ),
        )
        .where(BookORM.id == book_id.value, BookORM.user_id == user_id.value)
        .order_by(HighlightORM.id)
    )


def _highlight_locator_row(highlight_id: HighlightId, user_id: UserId) -> Select[Any]:
    # The highlight carries its own user, so the book row's owner is not checked:
    # R4.2 leaves a stranger's highlights on another user's book row, and each of
    # those is its owner's to read.
    return select(HighlightORM.id, HighlightORM.locator).where(
        HighlightORM.id == highlight_id.value,
        HighlightORM.user_id == user_id.value,
        HighlightORM.deleted_at.is_(None),
    )
