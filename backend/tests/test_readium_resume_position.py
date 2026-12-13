"""The reading-position read -- where the web reader opens a book (R4.4, #830).

The browser's own locator is stored on ``web_reading_positions`` and served as it
was sent. A KOReader session stores only the xpoint where it stopped; when it is
the later of the two, its caret Locator is derived from that xpoint against the
book's EPUB, ``minimal.epub``.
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
from src.domain.common.value_objects import CharacterOffset
from tests.conftest import create_test_reading_session
from tests.fakes import ObservedReadiumBookLocations
from tests.readium_helpers import assert_another_users_book_is_not_found, hold_publication_cookie
from tests.test_locator_ingest import (
    CH1_P4,
    CH1_P4_SELECTOR,
    SESSION_END,
    SESSION_END_SELECTOR,
    UNPLACEABLE_START,
)

MEDIA_TYPE = "application/xhtml+xml"
CH2_XPOINT = "/body/DocFragment[2]/body/div[1]/p[1]"
CH1_OFFSET = 136
CH2_OFFSET = CharacterOffset(193)

NOON = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)
NOON_ON_THE_WIRE = "2026-05-01T12:00:00Z"

# The navigator's own document, including `totalProgression`, which nothing
# server-side derives. Every field here is one the schema declares, so it all comes back.
BROWSER_LOCATOR: dict[str, Any] = {
    "href": "resources/OEBPS/chapter2.xhtml",
    "type": MEDIA_TYPE,
    "locations": {
        "progression": 0.4,
        "totalProgression": 0.65,
        "cssSelector": "#second > p:nth-child(2)",
    },
    "text": {"highlight": "Morning arrived without ceremony"},
}


def url(book_id: int) -> str:
    return f"/api/v1/readium/books/{book_id}/reading-position"


async def store_browser_position(
    db_session: AsyncSession,
    book: models.Book,
    user_id: int,
    recorded_at: datetime,
    locator: dict[str, Any] | None = None,
) -> None:
    """Put the row the browser's own write leaves behind in place."""
    db_session.add(
        models.WebReadingPosition(
            user_id=user_id,
            book_id=book.id,
            locator=locator if locator is not None else BROWSER_LOCATOR,
            xpoint=CH2_XPOINT,
            offset=CH2_OFFSET,
            updated_at=recorded_at,
            recorded_at=recorded_at,
        )
    )
    await db_session.commit()


async def store_session(
    db_session: AsyncSession,
    book: models.Book,
    user_id: int,
    end_time: datetime,
    stop: str = CH1_P4,
    device_id: str = "kobo-clara",
) -> None:
    """Put a pushed reading session in place, stopped at ``stop``."""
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


async def test_a_browser_position_is_answered_with_the_locator_the_navigator_sent(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_browser_position(db_session, readable_book, test_user.id, NOON)

    answer = await resume(client, readable_book)

    assert answer["source"] == "web"
    assert answer["locator"] == BROWSER_LOCATOR
    # Without the zone marker a browser reads the moment as local time, so a
    # reader two hours east of UTC would be told they read two hours ago.
    assert answer["recorded_at"] == NOON_ON_THE_WIRE


async def test_a_device_reading_session_is_answered_with_the_caret_locator_of_its_stop(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON)

    answer = await resume(client, readable_book)

    assert answer["source"] == "koreader"
    locator = answer["locator"]
    assert (locator["href"], locator["type"]) == ("resources/OEBPS/chapter1.xhtml", MEDIA_TYPE)
    assert locator["locations"]["cssSelector"] == CH1_P4_SELECTOR
    assert 0.0 < locator["locations"]["progression"] < 1.0
    assert locator["text"]["highlight"] == ""
    assert locator["text"]["after"].startswith("Nothing else in the house moved")
    assert answer["recorded_at"] == NOON_ON_THE_WIRE


async def test_a_device_reading_session_later_than_the_browser_position_wins_from_one_parse(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
    observed_book_locations: ObservedReadiumBookLocations,
) -> None:
    await store_browser_position(db_session, readable_book, test_user.id, NOON)
    await store_session(
        db_session, readable_book, test_user.id, NOON + timedelta(minutes=1), SESSION_END
    )

    answer = await resume(client, readable_book)

    assert answer["source"] == "koreader"
    assert answer["locator"]["locations"]["cssSelector"] == SESSION_END_SELECTOR
    assert moment(answer) == NOON + timedelta(minutes=1)
    assert (observed_book_locations.opens, observed_book_locations.locator_calls) == (1, 1)


async def test_a_browser_position_later_than_the_device_reading_session_wins_without_a_parse(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
    observed_book_locations: ObservedReadiumBookLocations,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON)
    await store_browser_position(
        db_session, readable_book, test_user.id, NOON + timedelta(minutes=1)
    )

    answer = await resume(client, readable_book)

    assert answer["source"] == "web"
    assert answer["locator"] == BROWSER_LOCATOR
    assert moment(answer) == NOON + timedelta(minutes=1)
    assert observed_book_locations.opens == 0


async def test_the_latest_of_several_device_reading_sessions_is_the_one_answered(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON + timedelta(hours=1))
    await store_session(
        db_session,
        readable_book,
        test_user.id,
        NOON,
        stop=SESSION_END,
        device_id="kindle",
    )

    answer = await resume(client, readable_book)

    assert answer["locator"]["href"] == "resources/OEBPS/chapter1.xhtml"
    assert moment(answer) == NOON + timedelta(hours=1)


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
        stop=SESSION_END,
        device_id="kindle",
    )

    answer = await resume(client, readable_book)

    assert answer["locator"]["href"] == "resources/OEBPS/chapter2.xhtml"


async def test_a_tie_goes_to_the_browsers_own_locator(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    """At the same moment the exact locator beats one reconstructed beside it."""
    await store_browser_position(db_session, readable_book, test_user.id, NOON)
    await store_session(db_session, readable_book, test_user.id, NOON)

    answer = await resume(client, readable_book)

    assert answer["source"] == "web"
    assert answer["locator"] == BROWSER_LOCATOR


async def test_a_reading_session_the_web_reader_wrote_is_no_device_candidate(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    """It describes the same moment as the position beside it, by the server's clock."""
    await store_browser_position(db_session, readable_book, test_user.id, NOON)
    await store_session(
        db_session,
        readable_book,
        test_user.id,
        NOON + timedelta(seconds=30),
        device_id=WEB_READER_DEVICE_ID,
    )

    answer = await resume(client, readable_book)

    assert answer["source"] == "web"
    assert answer["locator"] == BROWSER_LOCATOR
    assert moment(answer) == NOON


async def test_another_users_position_on_this_book_is_not_answered(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    """A position row carries its own reader, and the book id alone would reach this one."""
    stranger = models.User(email="stranger-position@test.com", hashed_password="x")
    db_session.add(stranger)
    await db_session.commit()
    await store_browser_position(db_session, readable_book, stranger.id, NOON + timedelta(hours=1))
    await store_session(db_session, readable_book, test_user.id, NOON)

    answer = await resume(client, readable_book)

    assert answer["source"] == "koreader"
    assert moment(answer) == NOON


async def test_another_users_reading_session_on_this_book_is_not_answered(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    stranger = models.User(email="stranger-resume@test.com", hashed_password="x")
    db_session.add(stranger)
    await db_session.commit()
    await store_session(db_session, readable_book, stranger.id, NOON + timedelta(hours=1))
    await store_browser_position(db_session, readable_book, test_user.id, NOON)

    answer = await resume(client, readable_book)

    assert answer["source"] == "web"
    assert moment(answer) == NOON


async def test_a_later_stop_the_book_cannot_place_gives_way_to_the_browser_position(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_browser_position(db_session, readable_book, test_user.id, NOON)
    await store_session(
        db_session,
        readable_book,
        test_user.id,
        NOON + timedelta(minutes=1),
        stop=UNPLACEABLE_START,
    )

    with capture_logs() as logs:
        answer = await resume(client, readable_book)

    assert answer["source"] == "web"
    assert answer["locator"] == BROWSER_LOCATOR
    assert [entry["log_level"] for entry in logs if entry["event"] == "resume_stop_not_placed"] == [
        "error"
    ]


async def test_a_stop_the_book_cannot_place_with_no_browser_position_answers_none(
    client: AsyncClient,
    db_session: AsyncSession,
    test_user: models.User,
    readable_book: models.Book,
) -> None:
    await store_session(db_session, readable_book, test_user.id, NOON, stop=UNPLACEABLE_START)

    assert await resume(client, readable_book) == {}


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
