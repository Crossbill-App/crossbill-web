"""Query adapter reading the xpoints of a book's highlights, to derive Locators from."""

from collections.abc import Sequence
from typing import Any

from sqlalchemy import Row, Select, and_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.web_reader.queries.highlight_locators import HighlightXPoints
from src.domain.common.value_objects import XPointRange
from src.domain.common.value_objects.ids import BookId, HighlightId, UserId
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class HighlightLocatorQuery:
    """Reads the xpoints of live highlights and the EPUB file they lie in."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def xpoints_for_book(self, book_id: BookId, user_id: UserId) -> HighlightXPoints | None:
        """Return the book's live highlights, or ``None`` if no such book."""
        result = await self.db.execute(_book_rows(book_id, user_id))
        rows = result.all()
        if not rows:
            return None
        # A book with no live highlights still answers one row, whose highlight
        # columns are the outer join's nulls.
        return _xpoints(rows[0].ebook_file, [row for row in rows if row.id is not None])

    async def xpoints_for_highlight(
        self, highlight_id: HighlightId, user_id: UserId
    ) -> HighlightXPoints | None:
        """Return the one highlight, or ``None`` if the user has no live one."""
        result = await self.db.execute(_highlight_row(highlight_id, user_id))
        row = result.one_or_none()
        return _xpoints(row.ebook_file, [row]) if row is not None else None


def _xpoints(ebook_file: str, rows: Sequence[Row[Any]]) -> HighlightXPoints:
    return HighlightXPoints(
        ebook_file=ebook_file,
        by_highlight={
            HighlightId(row.id): XPointRange.parse(row.start_xpoint, row.end_xpoint) for row in rows
        },
    )


_COLUMNS = (
    BookORM.ebook_file,
    HighlightORM.id,
    HighlightORM.start_xpoint,
    HighlightORM.end_xpoint,
)


# `Select[Any]`, not the named columns: a Row's attributes are `Any` whichever is
# declared, and naming them would claim the ones the outer join can null are not.
def _book_rows(book_id: BookId, user_id: UserId) -> Select[Any]:
    # The book is the driving table so that a book with no highlights still
    # yields a row: an empty result is the only signal for "no such book", and a
    # book with nothing in it must not be answered with a 404.
    return (
        select(*_COLUMNS)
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


def _highlight_row(highlight_id: HighlightId, user_id: UserId) -> Select[Any]:
    # The highlight carries its own user, so the book row's owner is not checked:
    # R4.2 leaves a stranger's highlights on another user's book row, and each of
    # those is its owner's to read.
    return (
        select(*_COLUMNS)
        .join(BookORM, BookORM.id == HighlightORM.book_id)
        .where(
            HighlightORM.id == highlight_id.value,
            HighlightORM.user_id == user_id.value,
            HighlightORM.deleted_at.is_(None),
        )
    )
