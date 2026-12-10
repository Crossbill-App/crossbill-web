"""Places, stops and Page Views in a made-up book, for tests that store Reading Sessions
below the endpoints."""

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.locations import Locator, LocatorLocations
from src.application.reading.placement import Stop
from src.application.reading.services.reading_session_recorder import ReadingSessionRecorder
from src.domain.common.value_objects import (
    CharacterOffset,
    CharacterRange,
    XPoint,
    XPointRange,
)
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.reading_place import ReadingPlace
from src.infrastructure.reading.orm.page_view_model import PageView as PageViewORM
from src.infrastructure.reading.orm.reading_session_model import (
    ReadingSession as ReadingSessionORM,
)
from src.infrastructure.reading.repositories.reading_session_store import ReadingSessionStore


def a_recorder(db_session: AsyncSession, minimum: timedelta) -> ReadingSessionRecorder:
    """The recorder on its real store, keeping sessions read for ``minimum``."""
    return ReadingSessionRecorder(ReadingSessionStore(db_session), minimum)


def place(paragraph: int) -> ReadingPlace:
    return ReadingPlace(
        XPoint.parse(f"/body/DocFragment[1]/body/div/p[{paragraph}]/text().0"),
        CharacterOffset(paragraph * 100),
    )


def locator_at(paragraph: int) -> Locator:
    return Locator(
        href="OEBPS/chapter1.xhtml",
        type="application/xhtml+xml",
        locations=LocatorLocations(progression=paragraph / 100),
    )


def stop_at(paragraph: int) -> Stop:
    return Stop(place(paragraph), locator_at(paragraph))


def shown(paragraph: int, seconds: int, at: datetime) -> PageView:
    """The screen from one paragraph to the next, shown at ``at`` for ``seconds``."""
    return PageView(
        xpoints=XPointRange(place(paragraph).xpoint, place(paragraph + 1).xpoint),
        offsets=CharacterRange(place(paragraph).offset, place(paragraph + 1).offset),
        shown_at=at,
        duration_ms=seconds * 1000,
    )


async def stored_sessions(db_session: AsyncSession) -> list[ReadingSessionORM]:
    """The stored Reading Sessions, oldest row first, read from the database afresh."""
    db_session.expire_all()
    return list(
        (await db_session.scalars(select(ReadingSessionORM).order_by(ReadingSessionORM.id))).all()
    )


async def stored_reading_seconds(
    db_session: AsyncSession, session_id: int | None = None
) -> list[float]:
    """How long each stored Page View lasted, of one session or of them all."""
    durations = select(PageViewORM.duration_ms)
    if session_id is not None:
        durations = durations.where(PageViewORM.reading_session_id == session_id)
    return [duration / 1000 for duration in await db_session.scalars(durations)]
