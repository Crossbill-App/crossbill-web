"""Builds and sends the e-reader's Pushes, and reads back what a Push stored and refused
and the Character Offsets of a stored row.
"""

from collections.abc import MutableMapping
from typing import Any

from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects import CharacterOffset
from tests.conftest import EREADER_BOOK_ID, MINIMUM_READING_TIME_SECONDS
from tests.minimal_epub import CH1_P1, CH2_P1


def offsets(
    row: models.Highlight | models.PageView | models.Chapter,
) -> tuple[CharacterOffset | None, CharacterOffset | None]:
    return row.start_offset, row.end_offset


def at(start: int, end: int) -> tuple[CharacterOffset, CharacterOffset]:
    return CharacterOffset(start), CharacterOffset(end)


def highlight(text: str, start: str, end: str) -> dict[str, Any]:
    """One highlight as the plugin sends it."""
    return {
        "text": text,
        "datetime": "2024-01-15 14:30:22",
        "start_xpoint": start,
        "end_xpoint": end,
    }


async def push_ereader_highlights(
    plugin_client: AsyncClient, highlights: list[dict[str, Any]]
) -> Response:
    return await plugin_client.post(
        "/api/v1/highlights/push",
        json={"ereader_book_id": EREADER_BOOK_ID, "highlights": highlights},
    )


async def stored(db_session: AsyncSession, text: str) -> models.Highlight:
    db_session.expire_all()
    result = await db_session.execute(select(models.Highlight).filter_by(text=text))
    return result.scalar_one()


def refusal_events(logs: list[MutableMapping[str, Any]]) -> list[str]:
    """The events logged for each Refusal, in the order logged."""
    return [entry["event"] for entry in logs if entry["event"].startswith("refusing_")]


def refusals_of_page_views(logs: list[MutableMapping[str, Any]]) -> list[str]:
    """The reason logged for each refused Page View, in the order refused."""
    return [entry["reason"] for entry in logs if entry["event"] == "refusing_page_view"]


def page_view(
    start_xpoint: str,
    end_xpoint: str,
    shown_at: str = "10:05:00",
    duration_seconds: int = MINIMUM_READING_TIME_SECONDS,
) -> dict[str, Any]:
    """One Page View as the plugin sends it, shown at ``shown_at`` on 2024-01-15."""
    return {
        "start_xpoint": start_xpoint,
        "end_xpoint": end_xpoint,
        "shown_at": f"2024-01-15T{shown_at}Z",
        "duration_seconds": duration_seconds,
    }


# Chapter one's first paragraph to chapter two's; a session of it alone stops at offset 11.
ACROSS_CHAPTERS = page_view(CH1_P1, CH2_P1)


def reading_session(device_id: str, *page_views: dict[str, Any]) -> dict[str, Any]:
    """One session as the plugin sends it, an hour long, showing ``ACROSS_CHAPTERS`` when
    no Page View is given."""
    return {
        "start_time": "2024-01-15T10:00:00Z",
        "end_time": "2024-01-15T11:00:00Z",
        "device_id": device_id,
        "page_views": list(page_views or [ACROSS_CHAPTERS]),
    }


async def push_ereader_sessions(
    plugin_client: AsyncClient, sessions: list[dict[str, Any]]
) -> Response:
    return await plugin_client.post(
        "/api/v1/reading_sessions/push",
        json={"ereader_book_id": EREADER_BOOK_ID, "reading_sessions": sessions},
    )


async def stored_session(db_session: AsyncSession, device_id: str) -> models.ReadingSession:
    db_session.expire_all()
    result = await db_session.execute(select(models.ReadingSession).filter_by(device_id=device_id))
    return result.scalar_one()
