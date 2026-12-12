"""The reading-position write -- what a browser stores, and the sessions its Page Views join.

``minimal.epub`` is the book throughout. Its chapter one holds the same sentence
twice, which is what makes an ambiguous quote observable, and each chapter holds one
sentence that occurs nowhere else.

Every write is driven through an overridden ``reader_now``: the store orders writes on
the server's clock, so two writes a test means to be apart have to be apart.
"""

from collections.abc import Iterator, MutableMapping
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, TypedDict, Unpack

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status
from structlog.testing import capture_logs

from src import models
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import CharacterOffset
from src.infrastructure.reading.routers.reader_clock import reader_now
from src.infrastructure.web_reader.services.publication_token_service import (
    create_publication_token,
)
from src.main import app
from tests.conftest import create_test_book, store_epub
from tests.fakes import ObservedReadiumBookLocations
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

MINIMAL_EPUB_LENGTH = CharacterOffset(272)

IDLE_SECONDS = 1800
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
    page_views: list[dict[str, Any]] | None = None,
) -> Response:
    return await client.put(
        url(book.id),
        json={
            "locator": body,
            "page_views": page_views or [],
            "recorded_at": (recorded_at or START).isoformat(),
        },
    )


class WriteOptions(TypedDict, total=False):
    recorded_at: datetime | None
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
) -> datetime:
    """Carry the reader forward: advance the clock, then write from the moment it now is."""
    clock.advance(seconds)
    await accepted(client, book, body, recorded_at=clock.now)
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


async def test_a_write_stores_the_character_offset_of_the_position(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))

    # Chapter one's fourth paragraph starts 136 characters into the book.
    row = await stored_position(db_session, readable_book)
    assert row is not None
    assert row.offset == CharacterOffset(136)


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
    client: AsyncClient, readable_book: models.Book, clock: Clock
) -> None:
    """The write a closing tab sends and the one a page turn sends race by design."""
    await accepted(client, readable_book, locator(CH2_HREF, quote=CH2_QUOTE), recorded_at=clock.now)

    body = await accepted(
        client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE), recorded_at=clock.now
    )

    assert body["xpoint"] == CH2_XPOINT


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
    observed_book_locations: ObservedReadiumBookLocations,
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
    with capture_logs() as logs:
        response = await write(client, readable_book, locator(CH1_HREF, quote=THE_SAME_TWICE))

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_position(db_session, readable_book) is None
    assert [entry["event"] for entry in logs if entry["event"].startswith("refusing")] == [
        "refusing_weak_placement"
    ]


async def test_a_textless_locator_naming_only_an_element_is_rejected(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """No element fallback: ``cssSelector`` and ``fragments`` place nothing."""
    with capture_logs() as logs:
        response = await write(
            client, readable_book, locator(CH1_HREF, selector=CH1_SELECTOR, fragments=["#intro"])
        )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_position(db_session, readable_book) is None
    assert [entry["event"] for entry in logs if entry["event"].startswith("refusing")] == [
        "refusing_unplaceable_locator"
    ]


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
            ' "recorded_at": "' + START.isoformat() + '"}'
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


def refusals_of_page_views(logs: list[MutableMapping[str, Any]]) -> list[str]:
    return [entry["reason"] for entry in logs if entry["event"] == "refusing_page_view"]


def in_chapter_two(shown_ms_before_send: int, duration_ms: int) -> dict[str, Any]:
    """A screen showing chapter two's first paragraph, which starts at 193."""
    return page_view(
        shown_ms_before_send,
        duration_ms,
        start=locator(CH2_HREF, quote=CH2_QUOTE),
        end=locator(CH2_HREF, quote="one by one."),
    )


async def send(
    client: AsyncClient,
    book: models.Book,
    clock: Clock,
    page_views: list[dict[str, Any]],
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return await accepted(
        client,
        book,
        body or locator(CH2_HREF, quote=CH2_QUOTE),
        recorded_at=clock.now,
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


@pytest.fixture
async def a_minute_in(client: AsyncClient, readable_book: models.Book, clock: Clock) -> models.Book:
    """The book's position stored at chapter one at ``START``, a minute ago."""
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))
    clock.advance(60)
    return readable_book


async def test_a_page_view_is_stored_with_its_place_and_time(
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


async def test_a_write_without_page_views_stores_the_position_and_no_session(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await accepted(client, readable_book, locator(CH1_HREF, quote=CH1_QUOTE))

    assert await stored_position(db_session, readable_book) is not None
    assert await stored_sessions(db_session, readable_book) == []


async def test_the_first_page_views_begin_a_web_reader_session_stopped_where_the_last_shown_starts(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await send(
        client, readable_book, clock, [in_chapter_two(10_000, 5_000), page_view(50_000, 40_000)]
    )

    [session] = await stored_sessions(db_session, readable_book)
    assert session.device_id == WEB_READER_DEVICE_ID
    assert (as_aware(session.start_time), as_aware(session.end_time)) == (
        START - timedelta(seconds=50),
        START - timedelta(seconds=5),
    )
    assert (session.end_xpoint, session.end_offset) == (CH2_XPOINT, CharacterOffset(193))


async def test_a_session_stops_where_the_last_page_shown_starts_though_the_reader_went_back(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await send(client, readable_book, clock, [in_chapter_two(10_000, 10_000)])
    clock.advance(60)

    await send(client, readable_book, clock, [page_view(30_000, 20_000)])

    [session] = await stored_sessions(db_session, readable_book)
    assert as_aware(session.end_time) == clock.now - timedelta(seconds=10)
    assert session.end_offset == CharacterOffset(44)
    details = (await client.get(f"/api/v1/books/{readable_book.id}")).json()
    assert details["reading_offset"] == 44


@pytest.mark.parametrize(("gap", "sessions"), [(IDLE_SECONDS, 1), (IDLE_SECONDS + 1, 2)])
async def test_page_views_join_the_latest_session_up_to_the_idle_gap_after_it_ended(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    clock: Clock,
    gap: int,
    sessions: int,
) -> None:
    await send(client, readable_book, clock, [page_view(1_000, 1_000)])
    clock.advance(gap)

    await send(client, readable_book, clock, [page_view(0, 1_000)])

    assert len(await stored_sessions(db_session, readable_book)) == sessions
    assert len(await stored_page_views(db_session)) == 2


async def test_a_page_view_shown_before_the_latest_session_began_is_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """Another tab's write began a session since: the late screen joins nothing."""
    await send(client, readable_book, clock, [page_view(10_000, 10_000)])
    clock.advance(1)

    with capture_logs() as logs:
        await send(client, readable_book, clock, [page_view(30_000, 2_000)])

    [session] = await stored_sessions(db_session, readable_book)
    assert as_aware(session.start_time) == START - timedelta(seconds=10)
    assert [p.duration_ms for p in await stored_page_views(db_session)] == [10_000]
    assert refusals_of_page_views(logs) == ["late"]


async def test_an_overtaken_write_still_records_its_page_views(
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


async def test_a_page_view_without_a_firm_anchor_at_both_ends_is_refused(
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


async def test_a_write_missing_the_page_views_field_is_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    response = await client.put(
        url(readable_book.id),
        json={"locator": locator(CH1_HREF, quote=CH1_QUOTE), "recorded_at": START.isoformat()},
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_sessions(db_session, readable_book) == []


async def test_page_views_shown_outside_a_day_or_lasting_no_possible_time_are_refused(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    day_ms = 24 * 60 * 60 * 1000
    with capture_logs() as logs:
        await send(
            client,
            a_minute_in,
            clock,
            [
                page_view(-1_000, 500),
                page_view(day_ms + 1, 500),
                page_view(30_000, -500),
                page_view(30_000, 10**18),
                page_view(day_ms, 1_000),
            ],
        )

    assert [p.duration_ms for p in await stored_page_views(db_session)] == [1_000]
    assert refusals_of_page_views(logs) == [
        "outside_shown_window",
        "outside_shown_window",
        "end_before_start",
        "longer_than_limit",
    ]


async def test_a_page_view_whose_last_words_come_before_its_first_is_refused(
    client: AsyncClient, db_session: AsyncSession, a_minute_in: models.Book, clock: Clock
) -> None:
    with capture_logs() as logs:
        await send(
            client,
            a_minute_in,
            clock,
            [
                page_view(
                    30_000,
                    1_000,
                    start=locator(CH1_HREF, quote=LAST_WORDS),
                    end=locator(CH1_HREF, quote=FIRST_WORDS),
                )
            ],
        )

    assert await stored_page_views(db_session) == []
    assert refusals_of_page_views(logs) == ["end_before_start"]


@pytest.mark.parametrize("shown_ms_before_send", [10**18, -(10**18)])
async def test_a_page_view_shown_at_no_possible_time_refuses_the_write(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    clock: Clock,
    shown_ms_before_send: int,
) -> None:
    response = await write(
        client,
        readable_book,
        locator(CH2_HREF, quote=CH2_QUOTE),
        recorded_at=clock.now,
        page_views=[page_view(shown_ms_before_send, 500)],
    )

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_position(db_session, readable_book) is None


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
async def test_a_session_is_linked_to_the_highlights_on_its_page_views(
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
