"""The Web Reader's Page View write, and the Reading Sessions its Page Views are assigned to.

``minimal.epub`` is the book throughout. Its chapter one holds the same sentence
twice, which is what makes an ambiguous quote observable, and each chapter holds one
sentence that occurs nowhere else.

Every write is driven through an overridden ``reader_now``: a Page View's time is
counted back from the moment its write arrives.
"""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status
from structlog.testing import capture_logs

from src import models
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, CharacterOffset, UserId
from src.infrastructure.reading.routers.reader_clock import reader_now
from src.infrastructure.web_reader.services.publication_token_service import (
    create_publication_token,
)
from src.main import app
from tests.conftest import create_test_book, create_test_reading_session, store_epub
from tests.fakes import ObservedReadiumBookLocations
from tests.readium_helpers import another_users_book, present
from tests.test_locator_ingest import NOT_WELL_FORMED_EPUB, refusals_of_page_views
from tests.test_reading_sessions import highlights_starting_at, session_highlights

CH1_HREF = "resources/OEBPS/chapter1.xhtml"
CH2_HREF = "resources/OEBPS/chapter2.xhtml"
MEDIA_TYPE = "application/xhtml+xml"

# One sentence per chapter that occurs nowhere else in the book, and where each one
# is placed. `THE_SAME_TWICE` is chapter one's repeated sentence.
CH1_QUOTE = "Nothing else in the house moved"
CH1_SELECTOR = "#intro > p:nth-child(5)"
CH2_QUOTE = "Morning arrived without ceremony"
CH2_XPOINT = "/body/DocFragment[2]/body/div/p[1]/text().0"
THE_SAME_TWICE = "The lantern went out at midnight"

IDLE_GAP_SECONDS = 1800
START = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)

# The default Page View: the first and last words of chapter one's characters [44, 182).
FIRST_WORDS = "She wrote"
LAST_WORDS = "until morning."


def url(book_id: int) -> str:
    return f"/api/v1/readium/books/{book_id}/page-views"


def locator(
    href: str,
    quote: str | None = None,
    selector: str | None = None,
    progression: float | None = None,
) -> dict[str, Any]:
    """One Readium Locator as a navigator sends it, carrying only what is given."""
    locations: dict[str, Any] = {}
    if progression is not None:
        locations["progression"] = progression
    if selector is not None:
        locations["cssSelector"] = selector
    return {
        "href": href,
        "type": MEDIA_TYPE,
        "locations": locations,
        "text": {"highlight": quote} if quote is not None else {},
    }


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


def in_chapter_two(shown_ms_before_send: int, duration_ms: int) -> dict[str, Any]:
    """A Page View showing chapter two's first paragraph, which starts at 193."""
    return page_view(
        shown_ms_before_send,
        duration_ms,
        start=locator(CH2_HREF, quote=CH2_QUOTE),
        end=locator(CH2_HREF, quote="one by one."),
    )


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


async def write(
    client: AsyncClient, book: models.Book, page_views: list[dict[str, Any]]
) -> Response:
    return await client.post(url(book.id), json={"page_views": page_views})


async def send(client: AsyncClient, book: models.Book, page_views: list[dict[str, Any]]) -> None:
    response = await write(client, book, page_views)
    assert response.status_code == status.HTTP_204_NO_CONTENT, response.text
    assert response.content == b""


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


async def stored_page_views(db_session: AsyncSession) -> list[models.PageView]:
    rows = await db_session.execute(
        select(models.PageView)
        .order_by(models.PageView.shown_at)
        .execution_options(populate_existing=True)
    )
    return list(rows.scalars().all())


def shown_at(page_view: models.PageView) -> datetime:
    return page_view.shown_at.replace(tzinfo=UTC)


async def test_a_page_view_is_stored_with_its_place_and_time(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await send(client, readable_book, [page_view(50_000, 40_000)])

    [session] = await stored_sessions(db_session, readable_book)
    [stored] = await stored_page_views(db_session)
    assert stored.reading_session_id == session.id
    assert (stored.start_xpoint, stored.end_xpoint) == (
        "/body/DocFragment[1]/body/div/p[2]/text()[1].0",
        "/body/DocFragment[1]/body/div/p[4]/text().46",
    )
    assert (stored.start_offset, stored.end_offset) == (CharacterOffset(44), CharacterOffset(182))
    assert shown_at(stored) == START - timedelta(seconds=50)
    assert stored.duration_ms == 40_000


async def test_the_first_page_views_begin_a_reading_session_stopped_where_the_last_shown_starts(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await send(client, readable_book, [in_chapter_two(10_000, 5_000), page_view(50_000, 40_000)])

    [session] = await stored_sessions(db_session, readable_book)
    assert session.device_id == WEB_READER_DEVICE_ID
    assert (as_aware(session.start_time), as_aware(session.end_time)) == (
        START - timedelta(seconds=50),
        START - timedelta(seconds=5),
    )
    assert (session.stop_xpoint, session.stop_offset) == (CH2_XPOINT, CharacterOffset(193))


async def test_a_reading_session_stops_where_the_last_page_shown_starts_though_the_reader_went_back(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await send(client, readable_book, [in_chapter_two(10_000, 10_000)])
    clock.advance(60)

    await send(client, readable_book, [page_view(30_000, 20_000)])

    [session] = await stored_sessions(db_session, readable_book)
    assert as_aware(session.end_time) == clock.now - timedelta(seconds=10)
    assert session.stop_offset == CharacterOffset(44)
    details = (await client.get(f"/api/v1/books/{readable_book.id}")).json()
    assert details["latest_reading_offset"] == 44


async def test_the_book_resumes_at_the_stop_of_the_page_views_last_written(
    client: AsyncClient, readable_book: models.Book, clock: Clock
) -> None:
    await send(client, readable_book, [page_view(30_000, 10_000), in_chapter_two(10_000, 10_000)])

    response = await client.get(f"/api/v1/readium/books/{readable_book.id}/reading-position")

    answer = response.json()
    assert answer["source"] == "web"
    assert answer["locator"]["href"] == CH2_HREF
    assert datetime.fromisoformat(answer["recorded_at"]) == START


@pytest.mark.parametrize(("gap", "sessions"), [(IDLE_GAP_SECONDS, 1), (IDLE_GAP_SECONDS + 1, 2)])
async def test_page_views_extend_the_latest_reading_session_up_to_the_idle_gap_after_it_ended(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    clock: Clock,
    gap: int,
    sessions: int,
) -> None:
    await send(client, readable_book, [page_view(1_000, 1_000)])
    clock.advance(gap)

    await send(client, readable_book, [page_view(0, 1_000)])

    assert len(await stored_sessions(db_session, readable_book)) == sessions
    assert len(await stored_page_views(db_session)) == 2


async def test_a_page_view_shown_before_the_latest_reading_session_began_is_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    """Another tab's write began a session since: the late Page View is assigned to none."""
    await send(client, readable_book, [page_view(10_000, 10_000)])
    clock.advance(1)

    with capture_logs() as logs:
        await send(client, readable_book, [page_view(30_000, 2_000)])

    [session] = await stored_sessions(db_session, readable_book)
    assert as_aware(session.start_time) == START - timedelta(seconds=10)
    assert [p.duration_ms for p in await stored_page_views(db_session)] == [10_000]
    assert refusals_of_page_views(logs) == ["late"]


class WriterAheadOnTheBook:
    """The book lock, held by another write that commits the Reading Session it began
    while this one waits."""

    def __init__(self, db_session: AsyncSession, book: models.Book) -> None:
        self.db_session = db_session
        self.book = book
        self.locked: list[tuple[BookId, UserId]] = []

    async def lock(self, book_id: BookId, user_id: UserId) -> None:
        self.locked.append((book_id, user_id))
        await create_test_reading_session(
            self.db_session,
            self.book,
            user_id.value,
            start_time=START - timedelta(minutes=1),
            minutes=0,
            device_id=WEB_READER_DEVICE_ID,
        )


@pytest.fixture
def writer_ahead(
    db_session: AsyncSession, readable_book: models.Book
) -> Iterator[WriterAheadOnTheBook]:
    from src.core import container  # noqa: PLC0415

    writer = WriterAheadOnTheBook(db_session, readable_book)
    container.shared.book_lock.override(writer)
    try:
        yield writer
    finally:
        container.shared.book_lock.reset_override()


async def test_a_write_waiting_on_the_book_extends_the_reading_session_the_write_ahead_began(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    clock: Clock,
    writer_ahead: WriterAheadOnTheBook,
) -> None:
    """Two writes that both read no Reading Session before either commits would begin
    two; the lock is taken before the latest one is read."""
    await send(client, readable_book, [page_view(30_000, 20_000)])

    assert writer_ahead.locked == [(BookId(readable_book.id), UserId(readable_book.user_id))]
    [session] = await stored_sessions(db_session, readable_book)
    assert [p.duration_ms for p in await stored_page_views(db_session)] == [20_000]
    assert as_aware(session.start_time) == START - timedelta(minutes=1)


async def test_a_page_view_without_an_exact_placement_at_both_ends_is_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await send(
        client,
        readable_book,
        [
            page_view(50_000, 1_000, start=locator(CH1_HREF, quote=THE_SAME_TWICE)),
            page_view(50_000, 2_000, end=locator(CH1_HREF, quote="moved until evening.")),
            page_view(50_000, 3_000, end=locator(CH1_HREF, progression=0.9)),
            page_view(50_000, 4_000, start=locator("resources/OEBPS/chapter9.xhtml", quote="x")),
            page_view(50_000, 5_000, start=locator(CH1_HREF, selector=CH1_SELECTOR)),
            page_view(50_000, 6_000, start=locator(CH1_HREF, quote=CH1_QUOTE)),
        ],
    )

    [stored] = await stored_page_views(db_session)
    assert stored.duration_ms == 6_000
    assert stored.start_offset == CharacterOffset(136)


@pytest.mark.parametrize("body", [{"page_views": []}, {}])
async def test_a_write_without_page_views_is_refused(
    client: AsyncClient,
    db_session: AsyncSession,
    readable_book: models.Book,
    clock: Clock,
    body: dict[str, Any],
) -> None:
    response = await client.post(url(readable_book.id), json=body)

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert [error["loc"] for error in response.json()["detail"]] == [["body", "page_views"]]


async def test_page_views_shown_outside_a_day_or_lasting_no_possible_time_are_refused(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    day_ms = 24 * 60 * 60 * 1000
    with capture_logs() as logs:
        await send(
            client,
            readable_book,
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
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    with capture_logs() as logs:
        await send(
            client,
            readable_book,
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
    response = await write(client, readable_book, [page_view(shown_ms_before_send, 500)])

    assert response.status_code == status.HTTP_422_UNPROCESSABLE_ENTITY, response.text
    assert await stored_sessions(db_session, readable_book) == []


async def test_a_page_view_counts_only_if_it_stayed_on_screen_no_longer_than_the_idle_gap(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    gap_ms = IDLE_GAP_SECONDS * 1000
    await send(
        client,
        readable_book,
        [page_view(gap_ms + 1, gap_ms + 1), page_view(gap_ms, gap_ms), page_view(50_000, 40_000)],
    )

    assert [p.duration_ms for p in await stored_page_views(db_session)] == [gap_ms, 40_000]
    response = await client.get(f"/api/v1/books/{readable_book.id}/reading_sessions")
    (session,) = response.json()["items"]
    assert session["reading_seconds"] == IDLE_GAP_SECONDS + 40


async def test_a_reading_session_is_linked_to_the_highlights_on_its_page_views(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await highlights_starting_at(db_session, readable_book, 20, 60, 181, 182, 200)

    await send(client, readable_book, [page_view(50_000, 40_000)])

    [session] = await stored_sessions(db_session, readable_book)
    assert await session_highlights(client, readable_book) == {
        session.id: ["Starts at 60", "Starts at 181"]
    }


async def test_a_page_shown_again_links_its_highlights_once(
    client: AsyncClient, db_session: AsyncSession, readable_book: models.Book, clock: Clock
) -> None:
    await highlights_starting_at(db_session, readable_book, 60)

    await send(client, readable_book, [page_view(50_000, 1_000), page_view(20_000, 0)])
    clock.advance(60)
    await send(client, readable_book, [page_view(30_000, 10_000)])

    [session] = await stored_sessions(db_session, readable_book)
    assert await session_highlights(client, readable_book) == {session.id: ["Starts at 60"]}


async def test_a_write_reads_the_book_once(
    client: AsyncClient,
    readable_book: models.Book,
    clock: Clock,
    observed_book_locations: ObservedReadiumBookLocations,
) -> None:
    await send(client, readable_book, [page_view(50_000, 40_000), in_chapter_two(10_000, 5_000)])

    assert observed_book_locations.opens == 1


@pytest.mark.parametrize("epub", [b"not an archive at all", NOT_WELL_FORMED_EPUB])
async def test_a_book_whose_file_cannot_be_read_stores_nothing(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    storage_dir: Path,
    clock: Clock,
    epub: bytes,
) -> None:
    book = await create_test_book(db_session=db_session, user_id=test_user.id, title="Broken")
    await store_epub(db_session, book, storage_dir, epub, "broken.epub")

    response = await write(client, book, [page_view(50_000, 40_000)])

    assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE, response.text
    assert await stored_sessions(db_session, book) == []


async def test_another_users_book_is_not_found(
    client: AsyncClient, db_session: AsyncSession, clock: Clock
) -> None:
    theirs = await another_users_book(db_session)

    response = await write(client, theirs, [page_view(50_000, 40_000)])

    assert response.status_code == status.HTTP_404_NOT_FOUND, response.text
    assert response.json()["error"] == "not_found"
    assert await stored_sessions(db_session, theirs) == []


async def test_the_publication_cookie_alone_is_refused(
    browser_client: AsyncClient, db_session: AsyncSession, test_user: models.User
) -> None:
    book = await create_test_book(db_session=db_session, user_id=test_user.id, title="Cookie Only")
    token = create_publication_token(
        user_id=test_user.id, book_id=book.id, not_after=datetime.now(UTC) + timedelta(hours=1)
    )
    present(browser_client, token.value)

    response = await write(browser_client, book, [page_view(50_000, 40_000)])

    assert response.status_code == status.HTTP_401_UNAUTHORIZED, response.text
