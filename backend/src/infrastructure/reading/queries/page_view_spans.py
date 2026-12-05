"""Loads the Page Views of the reading sessions a query adapter selects."""

from collections import defaultdict
from datetime import timedelta

from sqlalchemy import ColumnElement, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.character_offset import CharacterRange
from src.domain.reading.services.read_text import PageViewSpan, ReadText
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
from src.infrastructure.reading.orm.reading_session_model import ReadingSession as ReadingSessionORM


async def fetch_page_view_spans(
    db: AsyncSession, *session_filters: ColumnElement[bool]
) -> dict[int, list[PageViewSpan]]:
    """The Page Views of every session matching ``session_filters``, by session id."""
    stmt = (
        select(
            PageViewORM.reading_session_id,
            PageViewORM.start_offset,
            PageViewORM.end_offset,
            PageViewORM.duration_ms,
        )
        .join(ReadingSessionORM, ReadingSessionORM.id == PageViewORM.reading_session_id)
        .where(*session_filters)
    )
    spans: dict[int, list[PageViewSpan]] = defaultdict(list)
    for row in (await db.execute(stmt)).all():
        spans[row.reading_session_id].append(
            PageViewSpan(
                CharacterRange(row.start_offset, row.end_offset),
                timedelta(milliseconds=row.duration_ms),
            )
        )
    return spans


async def fetch_read_text(
    db: AsyncSession, *session_filters: ColumnElement[bool]
) -> dict[int, ReadText]:
    """What every session matching ``session_filters`` read, by session id.

    A session without a Page View is missing from the result.
    """
    spans = await fetch_page_view_spans(db, *session_filters)
    return {session_id: ReadText.of(views) for session_id, views in spans.items()}
