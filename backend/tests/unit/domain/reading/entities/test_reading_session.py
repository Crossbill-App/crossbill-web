"""What a Reading Session takes from its Page Views, and what it refuses."""

from datetime import UTC, datetime, timedelta

import pytest

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import (
    BookId,
    Caret,
    CharacterOffset,
    CharacterRange,
    Placement,
    UserId,
    XPoint,
    XPointRange,
)
from src.domain.reading.entities.reading_session import ReadingSession, ReadingSessionRefusal
from src.domain.reading.value_objects.page_view import PageView

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
LATER = STARTED + timedelta(minutes=10)
MINIMUM = timedelta(minutes=2)


def a_page(number: int) -> XPoint:
    return XPoint.parse(f"/body/DocFragment[{number}]/body/div[1]/p[1]")


def offset_of(number: int) -> CharacterOffset:
    return CharacterOffset(number * 100)


def reaching(number: int) -> Caret:
    return Caret(a_page(number), offset=offset_of(number))


def shown(number: int, seconds: float, at: datetime = STARTED) -> PageView:
    """A Page View of the page ``number``, shown at ``at`` for ``seconds``."""
    return PageView(
        placement=Placement(
            xpoints=XPointRange(start=a_page(number), end=a_page(number + 1)),
            offsets=CharacterRange(offset_of(number), offset_of(number + 1)),
        ),
        shown_at=at,
        duration_ms=round(seconds * 1000),
    )


def created_from(
    *page_views: PageView, end_time: datetime = STARTED
) -> ReadingSession | ReadingSessionRefusal:
    return ReadingSession.create(
        user_id=UserId(1),
        book_id=BookId(2),
        start_time=STARTED,
        end_time=end_time,
        device_id="kobo-1",
        page_views=page_views,
        minimum_reading_time=MINIMUM,
    )


class TestCreating:
    def test_the_stop_is_the_start_of_the_page_view_shown_last(self) -> None:
        """Not the furthest in the book, nor the last in the list: a reader can page back,
        and what a reader sends can arrive out of order."""
        session = created_from(
            shown(2, seconds=60, at=STARTED + timedelta(minutes=5)),
            shown(9, seconds=60, at=STARTED + timedelta(minutes=1)),
        )

        assert isinstance(session, ReadingSession)
        assert session.stop == reaching(2)

    def test_a_reading_session_without_a_page_view_is_refused_for_that_before_its_times(
        self,
    ) -> None:
        ended = STARTED - timedelta(seconds=1)

        assert created_from(end_time=ended) == ReadingSessionRefusal.NO_PAGE_VIEW


class TestRefusal:
    """A session is kept when its Reading Time reaches the minimum, however long it
    ran; otherwise the refusal says why not."""

    def test_a_reading_session_whose_page_views_lasted_exactly_the_minimum_is_kept(self) -> None:
        session = created_from(shown(3, seconds=60), shown(4, seconds=60))

        assert isinstance(session, ReadingSession)

    def test_a_reading_session_that_ran_long_with_too_little_reading_time_is_too_short(
        self,
    ) -> None:
        session = created_from(shown(3, seconds=119.999), end_time=LATER)

        assert session == ReadingSessionRefusal.TOO_SHORT

    def test_a_short_reading_session_that_ends_before_it_starts_is_refused_for_its_times(
        self,
    ) -> None:
        ended = STARTED - timedelta(seconds=1)

        assert created_from(shown(3, seconds=1), end_time=ended) == (
            ReadingSessionRefusal.END_BEFORE_START
        )


def begun_from(*page_views: PageView) -> ReadingSession:
    return ReadingSession.begin(
        user_id=UserId(1), book_id=BookId(2), device_id="web", page_views=page_views
    )


def minutes_in(minutes: float) -> datetime:
    return STARTED + timedelta(minutes=minutes)


class TestExtendedSession:
    """A session the Web Reader begins and extends takes its times and stop from its Page Views."""

    def test_it_runs_from_the_first_shown_to_the_last_ended_and_stops_at_the_last_shown(
        self,
    ) -> None:
        session = begun_from(
            shown(5, seconds=30, at=minutes_in(3)),
            shown(4, seconds=90, at=minutes_in(1)),
        )

        assert session.start_time == minutes_in(1)
        assert session.end_time == minutes_in(3.5)
        assert session.stop == reaching(5)

    def test_a_reading_session_cannot_be_begun_without_a_page_view(self) -> None:
        with pytest.raises(DomainError):
            begun_from()

    def test_extending_moves_the_end_and_the_stop_to_the_page_views_it_brings(self) -> None:
        session = begun_from(shown(4, seconds=60, at=minutes_in(0)))

        session.extend(
            [shown(2, seconds=60, at=minutes_in(5)), shown(6, seconds=60, at=minutes_in(2))]
        )

        assert session.start_time == minutes_in(0)
        assert session.end_time == minutes_in(6)
        assert session.stop == reaching(2)

    def test_a_page_view_ending_before_the_reading_session_does_leaves_its_end(self) -> None:
        """Two writes' times drift by their network delay, so back-to-back pages can seem
        to overlap; the end never moves back for that."""
        session = begun_from(shown(4, seconds=120, at=minutes_in(0)))

        session.extend([shown(5, seconds=30, at=minutes_in(1))])

        assert session.end_time == minutes_in(2)
        assert session.stop == reaching(5)

    def test_a_page_view_shown_before_the_reading_session_started_is_refused(self) -> None:
        session = begun_from(shown(4, seconds=60, at=minutes_in(10)))

        with pytest.raises(DomainError):
            session.extend([shown(3, seconds=60, at=minutes_in(9))])
