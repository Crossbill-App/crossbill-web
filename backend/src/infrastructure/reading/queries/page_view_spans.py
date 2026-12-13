"""Loads the Page Views of the reading sessions a query adapter selects."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import timedelta
from itertools import groupby
from operator import attrgetter
from typing import Any

from sqlalchemy import ColumnElement, Row, Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.character_offset import CharacterRange
from src.domain.reading.services.read_text import PageViewSpan, PageViewTotals, ReadText
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM


async def fetch_read_text(
    db: AsyncSession, *reading_session_filters: ColumnElement[bool]
) -> ReadText:
    """What the Reading Sessions matching ``reading_session_filters`` read, taken together."""
    return ReadText.of(_span(row) for row in await db.execute(_select(reading_session_filters)))


async def fetch_page_view_totals_by_reading_session(
    db: AsyncSession, *reading_session_filters: ColumnElement[bool]
) -> Mapping[int, PageViewTotals]:
    """What the Page Views of each Reading Session matching ``reading_session_filters`` add
    up to, by Reading Session id. A Reading Session without a Page View read nothing, for no
    time."""
    # Spans are built and freed one Reading Session at a time: a year of them alive at
    # once sets off the garbage collector's full passes.
    rows = await db.execute(
        _select(reading_session_filters).order_by(PageViewORM.reading_session_id)
    )
    return defaultdict(
        lambda: PageViewTotals.of(()),
        {
            reading_session_id: PageViewTotals.of(_span(row) for row in reading_session_rows)
            for reading_session_id, reading_session_rows in groupby(
                rows, key=attrgetter("reading_session_id")
            )
        },
    )


def _select(reading_session_filters: Sequence[ColumnElement[bool]]) -> Select[Any]:
    return (
        select(
            PageViewORM.reading_session_id,
            PageViewORM.start_offset,
            PageViewORM.end_offset,
            PageViewORM.duration_ms,
        )
        .join(ReadingSessionORM, ReadingSessionORM.id == PageViewORM.reading_session_id)
        .where(*reading_session_filters)
    )


def _span(row: Row[Any]) -> PageViewSpan:
    return PageViewSpan(
        CharacterRange(row.start_offset, row.end_offset), timedelta(milliseconds=row.duration_ms)
    )
