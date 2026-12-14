"""The reading-position read -- where the Web Reader opens a book.

The answer is the Stop of the reader's latest Reading Session of the book, from any
device, as a caret Locator derived from its xpoint against the book's EPUB,
``minimal.epub``.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status
from structlog.testing import capture_logs

from src import models
from src.domain.common.devices import WEB_READER_DEVICE_ID
from tests.conftest import create_test_reading_session
from tests.fakes import ObservedReadiumBookLocations
from tests.readium_helpers import assert_another_users_book_is_not_found, hold_publication_cookie
from tests.test_locator_ingest import (
    CH1_P4,
    CH1_P4_SELECTOR,
    CH2_P1,
    CH2_P1_SELECTOR,
    UNPLACEABLE_START,
)

MEDIA_TYPE = "application/xhtml+xml"
CH1_HREF = "resources/OEBPS/chapter1.xhtml"
CH2_HREF = "resources/OEBPS/chapter2.xhtml"
CH1_OFFSET = 136

NOON = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
NOON_ON_THE_WIRE = "2026-05-01T12:00:00Z"


def url(book_id: int) -> str:
    return f"/api/v1/readium/books/{book_id}/reading-position"


async def store_session(
    db_session: AsyncSession,
    book: models.Book,
    user_id: int,
    end_time: datetime,
    stop: str = CH1_P4,
    device_id: str = "kobo-clara",
) -> None:
    """Put a Reading Session in place, stopped at ``stop``."""
    await create_test_reading_session(
        db_session,
        book,
        user_id,
        start_time=end_time - timedelta(minutes=20),
        minutes=20,
        stop_xpoint=stop,
        stop_offset=CH1_OFFSET,
        device_id=device_id,
    )


async def resume(client: AsyncClient, book: models.Book) -> dict[str, Any]:
    response = await client.get(url(book.id))
    assert response.status_code == status.HTTP_200_OK, response.text
    return response.json()


def moment(answer: dict[str, Any]) -> datetime:
    return datetime.fromisoformat(answer["recorded_at"])


async def test_a_book_read_nowhere_answers_a_position_of_none_rather_than_404(
    client: AsyncClient, readable_book: models.Book
) -> None:
    """Never opened is an ordinary state of an ordinary book."""
    assert await resume(client, readable_book) == {}


async def test_an_ereader_reading_session_is_answered_with_the_caret_locator_of_its_stop(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON)

    answer = await resume(client, readable_book)

    assert answer["source"] == "ereader"
    locator = answer["locator"]
    assert (locator["href"], locator["type"]) == (CH1_HREF, MEDIA_TYPE)
    assert locator["locations"]["cssSelector"] == CH1_P4_SELECTOR
    assert 0.0 < locator["locations"]["progression"] < 1.0
    assert locator["text"]["highlight"] == ""
    assert locator["text"]["after"].startswith("Nothing else in the house moved")
    # Without the zone marker a browser reads the moment as local time, so a
    # reader two hours east of UTC would be told they read two hours ago.
    assert answer["recorded_at"] == NOON_ON_THE_WIRE


async def test_a_web_reader_reading_session_is_answered_as_the_web_readers_own(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_session(
        db_session, readable_book, test_user.id, NOON, stop=CH2_P1, device_id=WEB_READER_DEVICE_ID
    )

    answer = await resume(client, readable_book)

    assert answer["source"] == "web"
    assert answer["locator"]["href"] == CH2_HREF
    assert answer["locator"]["locations"]["cssSelector"] == CH2_P1_SELECTOR
    assert answer["recorded_at"] == NOON_ON_THE_WIRE


@pytest.mark.parametrize(
    ("web_reader_ended", "source", "href"),
    [
        (NOON + timedelta(minutes=1), "web", CH2_HREF),
        (NOON - timedelta(minutes=1), "ereader", CH1_HREF),
    ],
)
async def test_the_reading_session_that_ended_last_is_answered_whichever_device_recorded_it(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
    web_reader_ended: datetime,
    source: str,
    href: str,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON)
    await store_session(
        db_session,
        readable_book,
        test_user.id,
        web_reader_ended,
        stop=CH2_P1,
        device_id=WEB_READER_DEVICE_ID,
    )

    answer = await resume(client, readable_book)

    assert (answer["source"], answer["locator"]["href"]) == (source, href)
    assert moment(answer) == max(NOON, web_reader_ended)


async def test_the_answer_reads_the_book_once(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
    observed_book_locations: ObservedReadiumBookLocations,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON)

    await resume(client, readable_book)

    assert (observed_book_locations.opens, observed_book_locations.locator_calls) == (1, 1)


async def test_a_book_read_nowhere_is_answered_without_reading_the_book(
    client: AsyncClient,
    readable_book: models.Book,
    observed_book_locations: ObservedReadiumBookLocations,
) -> None:
    await resume(client, readable_book)

    assert observed_book_locations.opens == 0


async def test_the_last_written_of_two_reading_sessions_ending_together_is_the_one_answered(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    """Two devices can report the same end time, and one place has to come back."""
    await store_session(db_session, readable_book, test_user.id, NOON)
    await store_session(
        db_session,
        readable_book,
        test_user.id,
        NOON,
        stop=CH2_P1,
        device_id="kindle",
    )

    answer = await resume(client, readable_book)

    assert answer["locator"]["href"] == CH2_HREF


async def test_another_users_reading_session_on_this_book_is_not_answered(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    stranger = models.User(email="stranger-resume@test.com", hashed_password="x")
    db_session.add(stranger)
    await db_session.commit()
    await store_session(
        db_session, readable_book, stranger.id, NOON + timedelta(hours=1), stop=CH2_P1
    )
    await store_session(db_session, readable_book, test_user.id, NOON)

    answer = await resume(client, readable_book)

    assert answer["locator"]["href"] == CH1_HREF
    assert moment(answer) == NOON


async def test_a_stop_the_book_cannot_place_answers_none_and_is_logged(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON - timedelta(hours=1))
    await store_session(db_session, readable_book, test_user.id, NOON, stop=UNPLACEABLE_START)

    with capture_logs() as logs:
        answer = await resume(client, readable_book)

    assert answer == {}
    assert [entry["log_level"] for entry in logs if entry["event"] == "resume_stop_not_placed"] == [
        "error"
    ]


async def test_a_derivation_that_raises_fails_the_read(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
    broken_locators: ObservedReadiumBookLocations,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON)

    with pytest.raises(RuntimeError, match="the locators broke"):
        await client.get(url(readable_book.id))


async def test_another_users_book_is_not_found(
    client: AsyncClient, db_session: AsyncSession
) -> None:
    await assert_another_users_book_is_not_found(client, db_session, url)


async def test_the_publication_cookie_alone_is_refused(
    browser_client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    test_book: models.Book,
) -> None:
    await hold_publication_cookie(browser_client, db_session, test_user.id, test_book)

    response = await browser_client.get(url(test_book.id))

    assert response.status_code == status.HTTP_401_UNAUTHORIZED, response.text
