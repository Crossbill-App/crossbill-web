"""The reading-position write -- what a browser stores, and the sitting it opens (R4.4, #830).

``minimal.epub`` is the book throughout. Its chapter one holds the same sentence
twice, which is what makes an ambiguous quote observable, and each chapter holds one
sentence that occurs nowhere else.

Every write is driven through an overridden ``reader_now``: the store orders writes on
the server's clock, so two writes a test means to be apart have to be apart.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypedDict, Unpack

import pytest
from dependency_injector import providers
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from src import models
from src.application.library.locations import Locator
from src.application.reading.services.reading_session_recorder import ReadingSessionRecorder
from src.core import container
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import CharacterOffset, ReadingSessionId
from src.domain.reading.entities.reading_session import ReadingSession
from src.infrastructure.reading.repositories.reading_session_store import ReadingSessionStore
from src.infrastructure.reading.routers.reader_clock import reader_now
from src.infrastructure.web_reader.services.publication_token_service import (
    create_publication_token,
)
from src.main import app
from tests.conftest import MINIMUM_SESSION_SECONDS, create_test_book, store_epub
from tests.fakes import ObservedBookLocations
from tests.readium_helpers import another_users_book, fixture_bytes, present
from tests.test_locator_ingest import NOT_WELL_FORMED_EPUB
from tests.test_reading_sessions import highlights_starting_at, session_highlights

CH1_HREF = "resources/OEBPS/chapter1.xhtml"
CH2_HREF = "resources/OEBPS/chapter2.xhtml"
MEDIA_TYPE = "application/xhtml+xml"

# One sentence per chapter that occurs nowhere else in the book, and the place each
# one resolves to. `THE_SAME_TWICE` is chapter one's repeated sentence.
CH1_QUOTE = "Nothing else in the house moved"
CH1_XPOINT = "/body/DocFragment[1]/body/div/p[4]/text().0"
CH1_SELECTOR = "#intro > p:nth-child(5)"
CH2_QUOTE = "Morning arrived without ceremony"
CH2_XPOINT = "/body/DocFragment[2]/body/div/p[1]/text().0"
CH2_HEADING_XPOINT = "/body/DocFragment[2]/body/div/h1/text().0"
THE_SAME_TWICE = "The lantern went out at midnight"

# Chapter one's heading opens the book; chapter two's first paragraph starts at 193.
CH1_HEADING = "Chapter One"
MINIMAL_EPUB_LENGTH = CharacterOffset(272)

IDLE_SECONDS = 1800
MINIMUM_SESSION_MS = MINIMUM_SESSION_SECONDS * 1000
START = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


def url(book_id: int) -> str:
    return f"/api/v1/readium/books/{book_id}/reading-position"


def locator(
    href: str,
    quote: str | None = None,
    selector: str | None = None,
    progression: float | None = None,
    fragments: list[str] | None = None,
    position: int | None = None,
) -> dict[str, Any]:
    """One Readium Locator as a navigator sends it, carrying only what is given."""
    locations: dict[str, Any] = {}
    if progression is not None:
        locations["progression"] = progression
    if selector is not None:
        locations["cssSelector"] = selector
    if fragments is not None:
        locations["fragments"] = fragments
    if position is not None:
        locations["position"] = position
    return {
        "href": href,
        "type": MEDIA_TYPE,
        "locations": locations,
        "text": {"highlight": quote} if quote is not None else {},
    }


class Clock:
    """The server clock the route reads, under the test's control."""

    def __init__(self, now: datetime) -> None:
        self.now = now

    def advance(self, seconds: int) -> None:
        self.now += timedelta(seconds=seconds)


@pytest.fixture
def clock(client: AsyncClient) -> Iterator[Clock]:
    """Pin ``reader_now``. Depends on ``client``, whose teardown clears the overrides."""
    pinned = Clock(START)
    app.dependency_overrides[reader_now] = lambda: pinned.now
    yield pinned
    del app.dependency_overrides[reader_now]


@pytest.fixture
async def readable_book(
    db_session: AsyncSession, test_book: models.Book, storage_dir: Path
) -> models.Book:
    """The user's own book, with ``minimal.epub`` on disk to place positions against."""
    await store_epub(db_session, test_book, storage_dir, fixture_bytes("minimal"))
    test_book.total_characters = MINIMAL_EPUB_LENGTH
    await db_session.commit()
    return test_book


async def write(
    client: AsyncClient,
    book: models.Book,
    body: dict[str, Any],
    recorded_at: datetime | None = None,
    closing: bool = False,
    opening: bool = False,
    page_views: list[dict[str, Any]] | None = None,
) -> Response:
    return await client.put(
        url(book.id),
        json={
            "locator": body,
            "page_views": page_views or [],
            "recorded_at": (recorded_at or START).isoformat(),
            "opening": opening,
            "closing": closing,
        },
    )


class WriteOptions(TypedDict, total=False):
    recorded_at: datetime | None
    closing: bool
    opening: bool
    page_views: list[dict[str, Any]] | None


async def accepted(
    client: AsyncClient, book: models.Book, body: dict[str, Any], **options: Unpack[WriteOptions]
) -> dict[str, Any]:
    response = await write(client, book, body, **options)
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


async def moved_on(
    clock: Clock,
    seconds: int,
    client: AsyncClient,
    book: models.Book,
    body: dict[str, Any],
    closing: bool = False,
) -> datetime:
    """Carry the reader forward: advance the clock, then write from the moment it now is."""
    clock.advance(seconds)
    await accepted(client, book, body, recorded_at=clock.now, closing=closing)
    return clock.now


async def stored_position(
    db_session: AsyncSession, book: models.Book
) -> models.WebReadingPosition | None:
    # `populate_existing` rather than `expire_all`: the request wrote through this same
    # session, and an instance it already holds would otherwise come back unrefreshed.
    rows = await db_session.execute(
        select(models.WebReadingPosition)
        .filter_by(book_id=book.id)
        .execution_options(populate_existing=True)
    )
    return rows.scalars().one_or_none()


async def stored_sessions(
    db_session: AsyncSession, book: models.Book
) -> list[models.ReadingSession]:
    rows = await db_session.execute(
        select(models.ReadingSession)
        .filter_by(book_id=book.id)
        .order_by(models.ReadingSession.start_time)
        .execution_options(populate_existing=True)
    )
    return list(rows.scalars().all())


async def stopped_offset(db_session: AsyncSession, book: models.Book) -> CharacterOffset:
    [session] = await stored_sessions(db_session, book)
    return session.end_offset


async def read_into_chapter_two(client: AsyncClient, book: models.Book, clock: Clock) -> None:
    """Open the book in chapter one, then move on to chapter two a minute later."""
    await accepted(client, book, locator(CH1_HREF, quote=CH1_QUOTE))
    await moved_on(clock, 60, client, book, locator(CH2_HREF, quote=CH2_QUOTE))


async def test_a_write_stores_the_locator_and_the_xpointer(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    body = await accepted(
        client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE, progression=0.8)
    )

    assert body["xpoint"] == CH1_XPOINT
    assert body["locator"]["href"] == CH1_HREF
    assert body["locator"]["text"]["highlight"] == CH1_QUOTE
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.xpoint == CH1_XPOINT
    assert row.locator["href"] == CH1_HREF
    assert row.locator["locations"] == {"progression": 0.8}


async def test_a_synthetic_page_an_older_browser_sends_is_neither_refused_nor_stored(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    body = await accepted(
        client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE, progression=0.8, position=3)
    )

    assert body["locator"]["locations"] == {"progression": 0.8}
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.locator["locations"] == {"progression": 0.8}


async def test_a_write_opens_a_reading_session_the_position_points_at(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), recorded_at=START)

    sessions = await stored_sessions(db_session, readable_book)
    assert len(sessions) == 1
    session = sessions[0]
    assert session.device_id == WEB_READER_DEVICE_ID
    assert (session.end_xpoint, session.end_offset) == (CH1_XPOINT, CharacterOffset(136))
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.reading_session_id == session.id


async def test_a_write_stores_the_character_offset_of_the_position_and_its_session(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))

    # Chapter one's fourth paragraph starts 136 characters into the book.
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.offset == CharacterOffset(136)
    [session] = await stored_sessions(db_session, readable_book)
    assert session.end_offset == CharacterOffset(136)


async def test_an_extended_session_stops_where_the_reader_is_whichever_way_they_moved(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await read_into_chapter_two(client, readable_book, clock)

    # Chapter two's first paragraph starts at 193, its heading at 182.
    assert await stopped_offset(db_session, readable_book) == CharacterOffset(193)

    await moved_on(clock, 60, client, readable_book, locator(CH2_HREF, quote="Chapter Two"))

    assert await stopped_offset(db_session, readable_book) == CharacterOffset(182)
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.offset == CharacterOffset(182)


async def test_a_session_carries_the_locators_the_browser_sent(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await read_into_chapter_two(client, readable_book, clock)

    session = (await stored_sessions(db_session, readable_book))[0]
    # Stored in the EPUB's own coordinates, as derived Locators are.
    assert session.end_locator["href"] == "OEBPS/chapter2.xhtml"


async def test_a_second_write_inside_the_idle_window_extends_the_same_session(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))

    later = await moved_on(
        clock, IDLE_SECONDS, client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE)
    )

    sessions = await stored_sessions(db_session, readable_book)
    assert len(sessions) == 1
    assert as_aware(sessions[0].end_time) == later
    assert sessions[0].end_xpoint == CH2_XPOINT


async def test_a_write_after_the_idle_window_starts_a_new_session(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))

    await moved_on(
        clock, IDLE_SECONDS + 1, client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE)
    )

    sessions = await stored_sessions(db_session, readable_book)
    assert len(sessions) == 2
    assert as_aware(sessions[0].end_time) == START
    assert sessions[1].end_xpoint == CH2_XPOINT
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.reading_session_id == sessions[1].id


async def test_opening_the_book_starts_a_session_though_the_reader_has_not_moved(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))

    clock.advance(60)
    await accepted(
        client,
        readable_book,
        locator(CH1_HREF, quote=CH1_QUOTE),
        recorded_at=clock.now,
        opening=True,
    )

    sessions = await stored_sessions(db_session, readable_book)
    assert len(sessions) == 2
    assert as_aware(sessions[1].start_time) == clock.now
    assert sessions[1].end_xpoint == CH1_XPOINT
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.reading_session_id == sessions[1].id


async def test_opening_starts_a_session_where_the_book_opened_though_another_tab_is_further_on(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await moved_on(clock, 60, client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE))
    clock.advance(10)

    await accepted(
        client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), recorded_at=START, opening=True
    )

    sessions = await stored_sessions(db_session, readable_book)
    assert len(sessions) == 2
    assert sessions[1].end_xpoint == CH1_XPOINT
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.xpoint == CH2_XPOINT


async def test_closing_deletes_a_session_whose_page_views_lasted_less_than_the_minimum(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """However long ago the session began: time without a page on screen is not reading."""
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), opening=True)
    clock.advance(MINIMUM_SESSION_SECONDS + 300)

    await send(
        client,
        readable_book,
        clock,
        [page_view(MINIMUM_SESSION_MS, MINIMUM_SESSION_MS - 1)],
        closing=True,
    )

    assert await stored_sessions(db_session, readable_book) == []
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.xpoint == CH2_XPOINT
    assert row.reading_session_id is None


async def test_closing_a_session_without_a_page_view_deletes_it_though_the_reader_moved(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), opening=True)

    await moved_on(
        clock,
        MINIMUM_SESSION_SECONDS + 300,
        client,
        readable_book,
        locator(CH2_HREF, quote=CH2_QUOTE),
        closing=True,
    )

    assert await stored_sessions(db_session, readable_book) == []


@pytest.fixture
async def the_minimum_in(
    client: AsyncClient, readable_book: models.Book, clock: Clock
) -> models.Book:
    """The book opened at chapter one, and read since for the minimum session duration."""
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), opening=True)
    clock.advance(MINIMUM_SESSION_SECONDS)
    return readable_book


async def test_closing_a_session_that_passes_the_filters_keeps_it(
    client: AsyncClient, db_session: AsyncSession, the_minimum_in: models.Book, clock: Clock
) -> None:
    await send(client, the_minimum_in, clock, [the_whole_minimum()], closing=True)

    sessions = await stored_sessions(db_session, the_minimum_in)
    assert len(sessions) == 1
    assert as_aware(sessions[0].end_time) == clock.now
    assert sessions[0].end_xpoint == CH2_XPOINT


async def test_closing_keeps_a_session_that_never_moved_when_it_has_a_page_view(
    client: AsyncClient, db_session: AsyncSession, the_minimum_in: models.Book, clock: Clock
) -> None:
    await send(
        client,
        the_minimum_in,
        clock,
        [the_whole_minimum()],
        body=locator(CH1_HREF, quote=CH1_QUOTE),
        closing=True,
    )

    [session] = await stored_sessions(db_session, the_minimum_in)
    assert session.end_xpoint == CH1_XPOINT


async def test_closing_keeps_a_session_whose_page_views_an_earlier_write_stored(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await send(client, a_minute_in, clock, [page_view(60_000, MINIMUM_SESSION_MS)])
    clock.advance(MINIMUM_SESSION_SECONDS)

    await send(client, a_minute_in, clock, [], closing=True)

    [session] = await stored_sessions(db_session, a_minute_in)
    assert as_aware(session.end_time) == clock.now
    assert [p.reading_session_id for p in await stored_page_views(db_session)] == [session.id]


@pytest.mark.parametrize(
    ("closing_ms", "kept"),
    [(MINIMUM_SESSION_MS // 2 - 1, 0), (MINIMUM_SESSION_MS // 2, 1)],
    ids=["short-of-the-minimum", "the-minimum"],
)
async def test_closing_adds_the_page_views_an_earlier_write_stored_to_its_own(
    client: AsyncClient,
    db_session: AsyncSession,
    a_minute_in: models.Book,
    clock: Clock,
    closing_ms: int,
    kept: int,
) -> None:
    half = MINIMUM_SESSION_MS // 2
    await send(client, a_minute_in, clock, [page_view(half, half)])
    clock.advance(MINIMUM_SESSION_SECONDS)

    await send(client, a_minute_in, clock, [page_view(closing_ms, closing_ms)], closing=True)

    assert len(await stored_sessions(db_session, a_minute_in)) == kept


async def test_a_closing_write_after_the_idle_window_records_no_new_session(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), opening=True)
    await moved_on(
        clock, MINIMUM_SESSION_SECONDS, client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE)
    )

    await moved_on(
        clock,
        IDLE_SECONDS + 1,
        client,
        readable_book,
        locator(CH2_HREF, quote=CH2_QUOTE, progression=0.5),
        closing=True,
    )

    sessions = await stored_sessions(db_session, readable_book)
    assert len(sessions) == 1
    assert sessions[0].end_xpoint == CH2_XPOINT


async def test_closing_ends_the_session_so_the_next_write_starts_a_new_one(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))
    clock.advance(MINIMUM_SESSION_SECONDS)
    await send(client, readable_book, clock, [the_whole_minimum()], closing=True)

    closed = await stored_position(db_session, readable_book)
    assert closed is not None
    assert closed.reading_session_id is None

    await moved_on(clock, 60, client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE))

    sessions = await stored_sessions(db_session, readable_book)
    assert len(sessions) == 2


async def test_an_older_recorded_at_does_not_move_the_position(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    # The first write is made at its own moment, not ahead of it: a position is never
    # stored as later than the request that carried it.
    await moved_on(clock, 60, client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE))
    clock.advance(10)

    body = await accepted(
        client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), recorded_at=START
    )

    assert body["xpoint"] == CH2_XPOINT
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.xpoint == CH2_XPOINT
    # The reader is still here, so the sitting runs on even though it learns nothing
    # about where they are.
    session = (await stored_sessions(db_session, readable_book))[0]
    assert as_aware(session.end_time) == START + timedelta(seconds=70)
    assert session.end_xpoint == CH2_XPOINT


async def test_a_clock_running_ahead_does_not_freeze_the_position(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """Unclamped, a sighting stamped next year would refuse every honest write until then."""
    await accepted(
        client,
        readable_book,
        locator(CH1_HREF, quote=CH1_QUOTE),
        recorded_at=START + timedelta(days=365),
    )

    await moved_on(clock, 60, client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE))

    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.xpoint == CH2_XPOINT


async def test_a_write_the_server_clock_cannot_separate_is_answered_not_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """The write a closing tab sends and the one a page turn sends race by design."""
    await accepted(client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE), recorded_at=clock.now)

    body = await accepted(
        client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), recorded_at=clock.now
    )

    assert body["xpoint"] == CH2_XPOINT
    assert len(await stored_sessions(db_session, readable_book)) == 1


async def test_a_jump_from_the_last_chapter_to_the_first_stays_one_session_stopped_at_the_first(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await opened(client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE))
    clock.advance(60)

    await send(
        client,
        readable_book,
        clock,
        [page_view(30_000, 20_000)],
        body=locator(CH1_HREF, quote=CH1_HEADING),
    )

    [session] = await stored_sessions(db_session, readable_book)
    assert as_aware(session.end_time) == clock.now
    assert session.end_offset == CharacterOffset(0)
    assert session.end_locator["href"] == "OEBPS/chapter1.xhtml"
    assert [p.reading_session_id for p in await stored_page_views(db_session)] == [session.id]
    details = (await client.get(f"/api/v1/books/{readable_book.id}")).json()
    assert (details["reading_offset"], details["progress_percent"]) == (0, 0)


async def test_a_locator_that_will_not_convert_is_rejected_and_stores_nothing(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    response = await write(client, readable_book, locator("resources/OEBPS/chapter9.xhtml"))

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_position(db_session, readable_book) is None
    assert await stored_sessions(db_session, readable_book) == []


async def test_a_write_and_its_page_views_read_the_book_once(
    client: AsyncClient,
    readable_book: models.Book,
    clock: Clock,
    observed_book_locations: ObservedBookLocations,
) -> None:
    await accepted(
        client,
        readable_book,
        locator(CH1_HREF, quote=CH1_QUOTE),
        page_views=[page_view(50_000, 40_000)],
    )

    assert observed_book_locations.opens == 1


async def test_a_quote_the_book_holds_twice_is_too_weak_to_store(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    response = await write(client, readable_book, locator(CH1_HREF, quote=THE_SAME_TWICE))

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_position(db_session, readable_book) is None


async def test_a_textless_locator_naming_only_an_element_is_rejected(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """No element fallback: ``cssSelector`` and ``fragments`` place nothing."""
    response = await write(
        client, readable_book, locator(CH1_HREF, selector=CH1_SELECTOR, fragments=["#intro"])
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_position(db_session, readable_book) is None


async def test_a_textless_locator_resolves_through_its_progression_whatever_element_it_names(
    client: AsyncClient, readable_book: models.Book, clock: Clock
) -> None:
    body = await accepted(
        client,
        readable_book,
        locator(CH2_HREF, selector="#second > p:nth-child(3)", progression=0.0),
    )

    assert body["xpoint"] == CH2_HEADING_XPOINT


async def test_a_locator_with_no_text_no_element_and_no_progression_is_rejected(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    response = await write(client, readable_book, locator(CH1_HREF))

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_position(db_session, readable_book) is None


async def test_a_book_whose_file_cannot_be_read_is_answered_apart_from_a_bad_locator(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    storage_dir: Path,
    clock: Clock,
) -> None:
    book = await create_test_book(db_session=db_session, user_id=test_user.id, title="Corrupt")
    await store_epub(db_session, book, storage_dir, b"not an archive at all", "corrupt.epub")

    response = await write(client, book, locator(CH1_HREF, quote=CH1_QUOTE))

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE, response.text
    assert await stored_position(db_session, book) is None


async def test_a_book_whose_text_cannot_be_read_stores_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    storage_dir: Path,
    clock: Clock,
) -> None:
    book = await create_test_book(db_session=db_session, user_id=test_user.id, title="Broken")
    await store_epub(db_session, book, storage_dir, NOT_WELL_FORMED_EPUB, "broken.epub")

    response = await write(client, book, locator(CH1_HREF, quote=CH1_QUOTE))

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE, response.text
    assert await stored_position(db_session, book) is None
    assert await stored_sessions(db_session, book) == []


async def test_another_users_book_is_not_found(
    client: AsyncClient, db_session: AsyncSession, clock: Clock
) -> None:
    theirs = await another_users_book(db_session)

    response = await write(client, theirs, locator(CH1_HREF, quote=CH1_QUOTE))

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    assert response.json()["error"] == "not_found"
    assert await stored_position(db_session, theirs) is None


async def test_the_publication_cookie_alone_is_refused(
    browser_client: AsyncClient, db_session: AsyncSession, test_user: models.User
) -> None:
    book = await create_test_book(db_session=db_session, user_id=test_user.id, title="Cookie Only")
    token = create_publication_token(
        user_id=test_user.id, book_id=book.id, not_after=datetime.now(UTC) + timedelta(hours=1)
    )
    present(browser_client, token.value)

    response = await write(browser_client, book, locator(CH1_HREF, quote=CH1_QUOTE))

    assert response.status_code == status.HTTP_401_UNAUTHORIZED, response.text


async def test_a_non_finite_progression_is_read_as_no_progression(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    # Degraded, not refused: a 422 quoting `NaN` back would not serialise, so the
    # locator is judged on what else it carries -- here, nothing.
    response = await client.put(
        url(readable_book.id),
        content=(
            '{"locator": {"href": "' + CH1_HREF + '", "type": "' + MEDIA_TYPE + '",'
            ' "locations": {"progression": NaN}, "text": {}}, "page_views": [],'
            ' "recorded_at": "' + START.isoformat() + '", "closing": false}'
        ),
        headers={"content-type": "application/json"},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert response.json()["error"] == "unprocessable_entity"
    assert await stored_position(db_session, readable_book) is None


# Page Views ride on the same write (#1032): the first and last words on screen as
# quotes, and the time as an offset back from the moment the write arrives.
FIRST_WORDS = "She wrote"
LAST_WORDS = "until morning."


def page_view(
    shown_ms_before_send: int,
    duration_ms: int,
    start: dict[str, Any] | None = None,
    end: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "start": start or locator(CH1_HREF, quote=FIRST_WORDS),
        "end": end or locator(CH1_HREF, quote=LAST_WORDS),
        "shown_ms_before_send": shown_ms_before_send,
        "duration_ms": duration_ms,
    }


def the_whole_minimum() -> dict[str, Any]:
    """A page on screen for the whole minimum session duration, up to the write."""
    return page_view(MINIMUM_SESSION_MS, MINIMUM_SESSION_MS)


async def send(
    client: AsyncClient,
    book: models.Book,
    clock: Clock,
    page_views: list[dict[str, Any]],
    body: dict[str, Any] | None = None,
    closing: bool = False,
) -> dict[str, Any]:
    return await accepted(
        client,
        book,
        body or locator(CH2_HREF, quote=CH2_QUOTE),
        recorded_at=clock.now,
        closing=closing,
        page_views=page_views,
    )


async def stored_page_views(db_session: AsyncSession) -> list[models.PageView]:
    rows = await db_session.execute(
        select(models.PageView)
        .order_by(models.PageView.shown_at)
        .execution_options(populate_existing=True)
    )
    return list(rows.scalars().all())


def shown_at(page_view: models.PageView) -> datetime:
    return page_view.shown_at.replace(tzinfo=UTC)


async def opened(client: AsyncClient, book: models.Book, body: dict[str, Any]) -> None:
    await accepted(client, book, body, recorded_at=START, opening=True)


@pytest.fixture
async def a_minute_in(client: AsyncClient, readable_book: models.Book, clock: Clock) -> models.Book:
    """The book opened at chapter one at ``START``, and read for a minute since."""
    await opened(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))
    clock.advance(60)
    return readable_book


async def test_a_batch_is_stored_on_the_session_the_write_extends(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await send(client, a_minute_in, clock, [page_view(50_000, 40_000)])

    [session] = await stored_sessions(db_session, a_minute_in)
    [stored] = await stored_page_views(db_session)
    assert stored.reading_session_id == session.id
    assert (stored.start_xpoint, stored.end_xpoint) == (
        "/body/DocFragment[1]/body/div/p[2]/text()[1].0",
        "/body/DocFragment[1]/body/div/p[4]/text().46",
    )
    assert (stored.start_offset, stored.end_offset) == (CharacterOffset(44), CharacterOffset(182))
    assert shown_at(stored) == START + timedelta(seconds=10)
    assert stored.duration_ms == 40_000


async def test_an_overtaken_write_adds_its_batch_to_the_stored_positions_session(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await send(client, a_minute_in, clock, [])

    body = await send(
        client,
        a_minute_in,
        clock,
        [page_view(30_000, 20_000)],
        body=locator(CH1_HREF, quote=CH1_QUOTE),
    )

    assert body["xpoint"] == CH2_XPOINT
    [session] = await stored_sessions(db_session, a_minute_in)
    [stored] = await stored_page_views(db_session)
    assert stored.reading_session_id == session.id
    assert shown_at(stored) == START + timedelta(seconds=30)
    assert session.end_xpoint == CH2_XPOINT


async def test_an_overtaken_write_drops_its_batch_when_no_session_is_open(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await opened(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))
    clock.advance(MINIMUM_SESSION_SECONDS)
    await send(client, readable_book, clock, [the_whole_minimum()], closing=True)

    await send(client, readable_book, clock, [page_view(30_000, 2_000)])

    assert len(await stored_sessions(db_session, readable_book)) == 1
    assert [p.duration_ms for p in await stored_page_views(db_session)] == [MINIMUM_SESSION_MS]


async def test_after_an_idle_gap_the_page_views_go_to_the_sitting_that_went_idle(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await send(client, a_minute_in, clock, [])
    clock.advance(IDLE_SECONDS + 1)
    since_start = (clock.now - START) // timedelta(milliseconds=1)

    await send(
        client,
        a_minute_in,
        clock,
        [
            page_view(since_start - 10_000, 20_000),
            page_view(since_start - 60_000, IDLE_SECONDS * 1000 + 1),
            page_view(600_000, 60_000),
            page_view(1_000, 500),
        ],
    )

    old, _new = await stored_sessions(db_session, a_minute_in)
    assert as_aware(old.end_time) == START + timedelta(seconds=60)
    assert [(p.reading_session_id, p.duration_ms) for p in await stored_page_views(db_session)] == [
        (old.id, 20_000),
        (old.id, 60_000),
        (old.id, 500),
    ]


async def test_a_closing_write_that_moves_nothing_after_an_idle_gap_keeps_its_page_views(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await send(client, a_minute_in, clock, [])
    clock.advance(IDLE_SECONDS + 1)

    await accepted(
        client,
        a_minute_in,
        locator(CH2_HREF, quote=CH2_QUOTE),
        recorded_at=START,
        closing=True,
        page_views=[page_view(IDLE_SECONDS * 1000, 20_000)],
    )

    [session] = await stored_sessions(db_session, a_minute_in)
    assert as_aware(session.end_time) == START + timedelta(seconds=60)
    assert [(p.reading_session_id, p.duration_ms) for p in await stored_page_views(db_session)] == [
        (session.id, 20_000)
    ]


async def test_a_page_view_without_a_firm_anchor_at_both_ends_is_dropped(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    body = await send(
        client,
        a_minute_in,
        clock,
        [
            page_view(50_000, 1_000, start=locator(CH1_HREF, quote=THE_SAME_TWICE)),
            page_view(50_000, 2_000, end=locator(CH1_HREF, quote="moved until evening.")),
            page_view(50_000, 3_000, end=locator(CH1_HREF, progression=0.9)),
            page_view(50_000, 4_000, start=locator("resources/OEBPS/chapter9.xhtml", quote="x")),
            page_view(50_000, 5_000, start=locator(CH1_HREF, selector=CH1_SELECTOR)),
            page_view(50_000, 6_000, start=locator(CH1_HREF, quote=CH1_QUOTE)),
        ],
    )

    assert body["xpoint"] == CH2_XPOINT
    [stored] = await stored_page_views(db_session)
    assert stored.duration_ms == 6_000
    assert stored.start_offset == CharacterOffset(136)


async def test_a_write_without_page_views_is_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    response = await client.put(
        url(readable_book.id),
        json={"locator": locator(CH1_HREF, quote=CH1_QUOTE), "recorded_at": START.isoformat()},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_sessions(db_session, readable_book) == []


@pytest.mark.parametrize(
    ("lasted", "kept"), [(MINIMUM_SESSION_SECONDS - 1, 0), (MINIMUM_SESSION_SECONDS, 1)]
)
async def test_a_closing_write_keeps_its_page_views_only_if_it_keeps_the_session(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    clock: Clock,
    lasted: int,
    kept: int,
) -> None:
    await opened(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))
    clock.advance(lasted)

    await send(
        client, readable_book, clock, [page_view(lasted * 1000, lasted * 1000)], closing=True
    )

    assert len(await stored_sessions(db_session, readable_book)) == kept
    assert len(await stored_page_views(db_session)) == kept


async def test_page_views_shown_outside_a_day_or_lasting_no_possible_time_are_dropped(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    day_ms = 24 * 60 * 60 * 1000
    await send(
        client,
        a_minute_in,
        clock,
        [
            page_view(-1_000, 500),
            page_view(day_ms + 1, 500),
            page_view(10**18, 500),
            page_view(30_000, -500),
            page_view(30_000, 10**18),
            page_view(day_ms, 1_000),
        ],
    )

    assert [p.duration_ms for p in await stored_page_views(db_session)] == [1_000]


async def test_a_page_view_counts_only_if_it_stayed_on_screen_no_longer_than_the_idle_gap(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    gap_ms = IDLE_SECONDS * 1000
    await send(
        client,
        a_minute_in,
        clock,
        [page_view(gap_ms + 1, gap_ms + 1), page_view(gap_ms, gap_ms), page_view(50_000, 40_000)],
    )

    assert [p.duration_ms for p in await stored_page_views(db_session)] == [gap_ms, 40_000]
    response = await client.get(f"/api/v1/books/{a_minute_in.id}/reading_sessions")
    (session,) = response.json()["items"]
    assert session["reading_seconds"] == IDLE_SECONDS + 40


# The default Page View shows chapter one's characters [44, 182).
async def test_a_sitting_is_linked_to_the_highlights_on_its_page_views(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await highlights_starting_at(db_session, a_minute_in, 20, 60, 181, 182, 200)

    await send(client, a_minute_in, clock, [page_view(50_000, 40_000)])

    [session] = await stored_sessions(db_session, a_minute_in)
    assert await session_highlights(client, a_minute_in) == {
        session.id: ["Starts at 60", "Starts at 181"]
    }


async def test_a_page_shown_again_links_its_highlights_once(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await highlights_starting_at(db_session, a_minute_in, 60)

    await send(client, a_minute_in, clock, [page_view(50_000, 1_000), page_view(20_000, 0)])
    clock.advance(60)
    await send(client, a_minute_in, clock, [page_view(30_000, 10_000)])

    [session] = await stored_sessions(db_session, a_minute_in)
    assert await session_highlights(client, a_minute_in) == {session.id: ["Starts at 60"]}


async def test_page_views_given_to_the_sitting_that_went_idle_link_to_it(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await highlights_starting_at(db_session, a_minute_in, 60)
    clock.advance(IDLE_SECONDS + 1)

    await send(client, a_minute_in, clock, [page_view(600_000, 60_000)])

    old, new = await stored_sessions(db_session, a_minute_in)
    assert await session_highlights(client, a_minute_in) == {old.id: ["Starts at 60"], new.id: []}


async def test_page_views_of_an_overtaken_write_link_to_the_stored_positions_sitting(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    await highlights_starting_at(db_session, a_minute_in, 60)
    await send(client, a_minute_in, clock, [])

    await send(
        client,
        a_minute_in,
        clock,
        [page_view(30_000, 20_000)],
        body=locator(CH1_HREF, quote=CH1_QUOTE),
    )

    [session] = await stored_sessions(db_session, a_minute_in)
    assert await session_highlights(client, a_minute_in) == {session.id: ["Starts at 60"]}


class _FailingStore(ReadingSessionStore):
    """The real store, but for a session insert that fails."""

    async def insert(self, session: ReadingSession, stop: Locator) -> ReadingSessionId:
        raise RuntimeError("the session could not be stored")


async def test_a_write_whose_session_cannot_be_stored_leaves_no_position_either(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """The position is claimed before the session is written, and neither is committed
    until both are."""
    container.shared.reading_session_recorder.override(
        providers.Factory(
            ReadingSessionRecorder,
            store=providers.Factory(_FailingStore, db=container.shared.db),
            minimum_reading_time=timedelta(seconds=MINIMUM_SESSION_SECONDS),
        )
    )
    try:
        with pytest.raises(RuntimeError):
            await write(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), opening=True)
    finally:
        container.shared.reading_session_recorder.reset_override()
    # What closing the request's own session does to anything it left uncommitted.
    await db_session.rollback()
    await db_session.refresh(readable_book)

    assert await stored_position(db_session, readable_book) is None
    assert await stored_sessions(db_session, readable_book) == []
