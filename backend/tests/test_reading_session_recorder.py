"""What the recorder keeps, refuses, drops and logs, whichever reader reports.

Driven at the recorder, with its real store and the real ``minimal.epub``: each
endpoint reaches these outcomes only through its own reader's transport.
"""

from collections.abc import Mapping, Sequence
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from structlog.testing import capture_logs

from src.application.library.locations import Locator, LocatorText
from src.application.library.protocols.book_locations_service import BookLocations
from src.application.reading.services.page_view_placement import (
    PageViewLimits,
    ReportedPageView,
)
from src.application.reading.services.reading_session_recorder import (
    ReadingSessionRecorder,
    ReportedSession,
)
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects import BookId, CharacterOffset, UserId, XPointRange
from src.domain.reading.entities.reading_session import ReadingSession, Refusal
from src.domain.reading.value_objects.page_view import PageView
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocationsService,
)
from src.models import Book
from tests.conftest import MINIMAL_EPUB
from tests.reading_session_helpers import (
    a_recorder,
    place,
    shown,
    stop_at,
    stored_reading_seconds,
    stored_sessions,
)
from tests.test_locator_ingest import CH1_P1, PLACEABLE_END, UNPLACEABLE_START

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
LATER = STARTED + timedelta(minutes=10)
READER = UserId(1)
MINIMUM = timedelta(minutes=2)


@pytest.fixture
def recorder(db_session: AsyncSession) -> ReadingSessionRecorder:
    return a_recorder(db_session, MINIMUM)


async def begun(
    recorder: ReadingSessionRecorder, book: Book, page_views: list[PageView]
) -> ReadingSession:
    return await recorder.begin(
        book_id=BookId(book.id),
        user_id=READER,
        device_id=WEB_READER_DEVICE_ID,
        at=STARTED,
        stop=stop_at(3),
        page_views=page_views,
    )


async def found_by_a_later_write(
    recorder: ReadingSessionRecorder, book: Book, page_views: list[PageView]
) -> ReadingSession:
    """A session begun with the Page Views, as a later write resumes it."""
    opened = await begun(recorder, book, page_views)
    session = await recorder.resume(opened.id, READER)
    assert session is not None
    return session


class TestEndingASession:
    async def test_a_session_read_for_the_minimum_is_kept(
        self, recorder: ReadingSessionRecorder, test_book: Book, db_session: AsyncSession
    ) -> None:
        session = await begun(recorder, test_book, [shown(3, 120, STARTED)])

        assert await recorder.end(session) is None

        assert [stored.id for stored in await stored_sessions(db_session)] == [session.id.value]

    async def test_a_session_read_for_less_is_deleted_as_too_short(
        self, recorder: ReadingSessionRecorder, test_book: Book, db_session: AsyncSession
    ) -> None:
        session = await begun(recorder, test_book, [shown(3, 119, STARTED)])

        with capture_logs() as logs:
            assert await recorder.end(session) is Refusal.TOO_SHORT

        assert logged(logs, "refusing_reading_session") == [Refusal.TOO_SHORT]

        assert await stored_sessions(db_session) == []
        assert sum(await stored_reading_seconds(db_session)) == 0

    async def test_a_session_nothing_was_shown_in_is_deleted_for_having_no_page_view(
        self, db_session: AsyncSession, test_book: Book
    ) -> None:
        recorder = a_recorder(db_session, timedelta())
        session = await begun(recorder, test_book, [])

        assert await recorder.end(session) is Refusal.NO_PAGE_VIEW

        assert await stored_sessions(db_session) == []

    async def test_page_views_of_earlier_writes_count_towards_the_minimum(
        self, recorder: ReadingSessionRecorder, test_book: Book, db_session: AsyncSession
    ) -> None:
        session = await found_by_a_later_write(recorder, test_book, [shown(3, 70, STARTED)])

        await recorder.extend(session, LATER, stop_at(4), [shown(4, 50, STARTED)])

        assert await recorder.end(session) is None
        assert sum(await stored_reading_seconds(db_session)) == 120

    async def test_page_views_added_without_extending_count_too(
        self, recorder: ReadingSessionRecorder, test_book: Book, db_session: AsyncSession
    ) -> None:
        session = await found_by_a_later_write(recorder, test_book, [shown(3, 70, STARTED)])

        await recorder.add_page_views(session, [shown(4, 50, STARTED)])

        assert await recorder.end(session) is None
        (stored,) = await stored_sessions(db_session)
        assert as_aware(stored.end_time) == STARTED


class TestExtendingASession:
    async def test_it_moves_the_end_and_the_stop_of_the_stored_session(
        self, recorder: ReadingSessionRecorder, test_book: Book, db_session: AsyncSession
    ) -> None:
        session = await begun(recorder, test_book, [])

        assert await recorder.extend(session, LATER, stop_at(9), [])

        (stored,) = await stored_sessions(db_session)
        assert as_aware(stored.end_time) == LATER
        assert stored.end_offset == place(9).offset

    async def test_page_views_an_earlier_call_stored_are_not_stored_again(
        self, recorder: ReadingSessionRecorder, test_book: Book, db_session: AsyncSession
    ) -> None:
        session = await begun(recorder, test_book, [shown(3, 70, STARTED)])

        await recorder.extend(session, LATER, None, [shown(4, 50, STARTED)])

        assert sum(await stored_reading_seconds(db_session)) == 120

    async def test_a_session_deleted_meanwhile_is_not_stored_again(
        self, recorder: ReadingSessionRecorder, test_book: Book, db_session: AsyncSession
    ) -> None:
        """Another tab's closing write ended it between this write's load and its save."""
        session = await found_by_a_later_write(recorder, test_book, [shown(3, 10, STARTED)])
        other_tabs = await recorder.resume(session.id, READER)
        assert other_tabs is not None
        await recorder.end(other_tabs)

        assert not await recorder.extend(session, LATER, None, [shown(4, 300, STARTED)])

        assert await stored_sessions(db_session) == []
        assert sum(await stored_reading_seconds(db_session)) == 0


@pytest.fixture(scope="module")
def book_locations() -> BookLocations:
    return CrossbillLocationBookLocationsService().open(MINIMAL_EPUB)


def by_xpoints(
    start: str = CH1_P1, end: str = PLACEABLE_END, seconds: int = 120
) -> ReportedPageView:
    """A Page View as KOReader reports one."""
    return ReportedPageView(
        edges=XPointRange.parse(start, end), shown_at=STARTED, duration_ms=seconds * 1000
    )


def by_quotes(first_words: str, last_words: str, seconds: int = 40) -> ReportedPageView:
    """A Page View as the Web Reader reports one, in chapter one."""
    first, last = (
        Locator(
            href="OEBPS/chapter1.xhtml",
            type="application/xhtml+xml",
            text=LocatorText(highlight=words),
        )
        for words in (first_words, last_words)
    )
    return ReportedPageView(edges=(first, last), shown_at=STARTED, duration_ms=seconds * 1000)


def reported(
    device_id: str, *page_views: ReportedPageView, ends: datetime = LATER
) -> ReportedSession:
    return ReportedSession(
        start_time=STARTED, end_time=ends, device_id=device_id, page_views=list(page_views)
    )


def logged(logs: Sequence[Mapping[str, object]], event: str) -> list[object]:
    """The reason of each log line of the event, in order."""
    return [line["reason"] for line in logs if line["event"] == event]


class TestRecordingWholeSessions:
    async def test_a_session_is_stored_with_its_page_views_and_where_it_stopped(
        self,
        recorder: ReadingSessionRecorder,
        test_book: Book,
        book_locations: BookLocations,
        db_session: AsyncSession,
    ) -> None:
        recorded = await recorder.record_sessions(
            BookId(test_book.id), READER, book_locations, [reported("kobo-1", by_xpoints())]
        )

        assert (recorded.created_count, recorded.refused_count) == (1, 0)
        (stored,) = await stored_sessions(db_session)
        assert stored.end_xpoint == CH1_P1
        assert stored.end_locator is not None
        assert await stored_reading_seconds(db_session) == [120]

    async def test_each_session_not_worth_keeping_is_refused_and_says_why(
        self,
        recorder: ReadingSessionRecorder,
        test_book: Book,
        book_locations: BookLocations,
        db_session: AsyncSession,
    ) -> None:
        with capture_logs() as logs:
            recorded = await recorder.record_sessions(
                BookId(test_book.id),
                READER,
                book_locations,
                [
                    reported("short", by_xpoints(seconds=119)),
                    reported("off-the-book", by_xpoints(UNPLACEABLE_START, UNPLACEABLE_START)),
                    reported("backwards", by_xpoints(), ends=STARTED - timedelta(seconds=1)),
                ],
            )

        assert (recorded.created_count, recorded.refused_count) == (0, 3)
        assert await stored_sessions(db_session) == []
        assert logged(logs, "refusing_reading_session") == [
            Refusal.TOO_SHORT,
            Refusal.NO_PAGE_VIEW,
            Refusal.END_BEFORE_START,
        ]
        assert logged(logs, "dropping_page_view") == ["not_in_book"]

    async def test_a_session_stored_before_is_skipped(
        self,
        recorder: ReadingSessionRecorder,
        test_book: Book,
        book_locations: BookLocations,
        db_session: AsyncSession,
    ) -> None:
        book_id = BookId(test_book.id)
        await recorder.record_sessions(
            book_id, READER, book_locations, [reported("kobo-1", by_xpoints())]
        )

        again = await recorder.record_sessions(
            book_id,
            READER,
            book_locations,
            [reported("kobo-1", by_xpoints()), reported("kobo-2", by_xpoints())],
        )

        assert (again.created_count, again.skipped_duplicate_count) == (1, 1)
        assert await stored_reading_seconds(db_session) == [120, 120]


class TestPlacingPageViews:
    async def test_a_page_view_reported_by_its_quotes_is_placed_like_one_by_its_xpoints(
        self, recorder: ReadingSessionRecorder, test_book: Book, book_locations: BookLocations
    ) -> None:
        (placed,) = await recorder.place_page_views(
            BookId(test_book.id), book_locations, [by_quotes("She wrote", "until morning.")]
        )

        assert (placed.offsets.start, placed.offsets.end) == (
            CharacterOffset(44),
            CharacterOffset(182),
        )
        assert placed.duration_ms == 40_000

    async def test_one_the_book_or_the_limits_refuse_is_dropped_and_says_why(
        self, recorder: ReadingSessionRecorder, test_book: Book, book_locations: BookLocations
    ) -> None:
        limits = PageViewLimits(
            now=STARTED + timedelta(hours=1),
            longest=timedelta(seconds=40),
            oldest=timedelta(hours=1),
        )
        with capture_logs() as logs:
            placed = await recorder.place_page_views(
                BookId(test_book.id),
                book_locations,
                [
                    by_quotes("She wrote", "until morning."),
                    by_quotes("She wrote", "until morning.", seconds=41),
                    by_quotes("Words this book does not hold", "until morning."),
                    by_quotes("The lantern went out at midnight", "until morning."),
                    by_xpoints(UNPLACEABLE_START, UNPLACEABLE_START),
                ],
                limits,
            )

        assert [page_view.duration_ms for page_view in placed] == [40_000]
        assert logged(logs, "dropping_page_view") == [
            "longer_than_limit",
            "not_in_book",
            "ambiguous_placement",
            "not_in_book",
        ]

    async def test_one_shown_before_the_oldest_the_limits_allow_is_dropped(
        self, recorder: ReadingSessionRecorder, test_book: Book, book_locations: BookLocations
    ) -> None:
        limits = PageViewLimits(
            now=STARTED + timedelta(hours=1, seconds=1),
            longest=timedelta(hours=1),
            oldest=timedelta(hours=1),
        )
        with capture_logs() as logs:
            placed = await recorder.place_page_views(
                BookId(test_book.id), book_locations, [by_xpoints()], limits
            )

        assert placed == []
        assert logged(logs, "dropping_page_view") == ["shown_time_out_of_range"]
