"""Loads the Page Views of the reading sessions a query adapter selects."""

from collections.abc import Sequence
from datetime import timedelta
from itertools import groupby
from operator import attrgetter
from typing import Any

from sqlalchemy import ColumnElement, Result, Row, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.character_offset import CharacterRange
from src.domain.reading.services.read_text import PageViewSpan, ReadText
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM


async def fetch_page_view_spans(
    db: AsyncSession, *session_filters: ColumnElement[bool]
) -> list[PageViewSpan]:
    """The Page Views of every session matching ``session_filters``."""
    return [_span(row) for row in await _fetch_rows(db, session_filters)]


async def fetch_read_text(
    db: AsyncSession, *session_filters: ColumnElement[bool]
) -> dict[int, ReadText]:
    """What every session matching ``session_filters`` read, by session id.

    A session without a Page View is missing from the result.
    """
    # Rows are read lazily and each session's spans freed once grouped: a year
    # of them alive at once sets off the garbage collector's full passes.
    rows = await _fetch_rows(db, session_filters)
    return {
        session_id: ReadText.of(_span(row) for row in session_rows)
        for session_id, session_rows in groupby(rows, key=attrgetter("reading_session_id"))
    }


async def _fetch_rows(
    db: AsyncSession, session_filters: Sequence[ColumnElement[bool]]
) -> Result[Any]:
    stmt = (
        select(
            PageViewORM.reading_session_id,
            PageViewORM.start_offset,
            PageViewORM.end_offset,
            PageViewORM.duration_ms,
        )
        .join(ReadingSessionORM, ReadingSessionORM.id == PageViewORM.reading_session_id)
        .where(*session_filters)
        .order_by(PageViewORM.reading_session_id)
    )
    return await db.execute(stmt)


def _span(row: Row[Any]) -> PageViewSpan:
    return PageViewSpan(
        CharacterRange(row.start_offset, row.end_offset), timedelta(milliseconds=row.duration_ms)
    )
