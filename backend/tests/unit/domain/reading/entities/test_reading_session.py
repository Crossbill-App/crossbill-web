"""What extending an ongoing session carries forward and what it refuses.

A session synced from an e-reader arrives complete; only the Web Reader, reporting
its position as it goes, extends one.
"""

from datetime import UTC, datetime, timedelta

import pytest

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    CharacterRange,
    UserId,
    XPoint,
    XPointRange,
)
from src.domain.reading.entities.reading_session import ReadingSession, Refusal
from src.domain.reading.value_objects.page_view import PageView
from src.domain.reading.value_objects.reading_place import ReadingPlace

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
LATER = STARTED + timedelta(minutes=10)


def a_page(number: int) -> XPoint:
    return XPoint.parse(f"/body/DocFragment[{number}]/body/div[1]/p[1]")


def offset_of(number: int) -> CharacterOffset:
    return CharacterOffset(number * 100)


def reaching(number: int) -> ReadingPlace:
    return ReadingPlace(a_page(number), offset=offset_of(number))


def shown(number: int, seconds: float, at: datetime = STARTED) -> PageView:
    """A screen of the page ``number``, shown at ``at`` for ``seconds``."""
    return PageView(
        xpoints=XPointRange(start=a_page(number), end=a_page(number + 1)),
        offsets=CharacterRange(offset_of(number), offset_of(number + 1)),
        shown_at=at,
        duration_ms=round(seconds * 1000),
    )


def created_from(*page_views: PageView) -> ReadingSession:
    return ReadingSession.create(
        user_id=UserId(1),
        book_id=BookId(2),
        start_time=STARTED,
        end_time=STARTED,
        device_id="kobo-1",
        page_views=page_views,
    )


def a_session(stopped_at: int = 1) -> ReadingSession:
    """A session begun at ``STARTED`` and stopped at the page ``stopped_at``, with no
    Reading Time yet."""
    return created_from(shown(stopped_at, seconds=0))


class TestCreating:
    def test_the_stop_is_the_start_of_the_page_view_shown_last(self) -> None:
        """Not the furthest in the book, nor the last in the list: a reader can page back,
        and a reader's report can arrive out of order."""
        session = created_from(
            shown(2, seconds=30, at=STARTED + timedelta(minutes=5)),
            shown(9, seconds=30, at=STARTED + timedelta(minutes=1)),
        )

        assert session.stopped_at == reaching(2)

    def test_a_session_without_a_page_view_cannot_be_created(self) -> None:
        with pytest.raises(DomainError):
            created_from()


class TestTheEndTime:
    def test_extending_moves_the_end_time_forward(self) -> None:
        session = a_session()

        session.extend_to(LATER)

        assert session.end_time == LATER

    def test_an_earlier_moment_leaves_the_end_time(self) -> None:
        """A write that overtook another must not shorten a session that really ran that long."""
        session = a_session()
        session.extend_to(LATER)

        session.extend_to(STARTED + timedelta(minutes=1))

        assert session.end_time == LATER

    def test_a_moment_before_the_session_started_is_refused(self) -> None:
        session = a_session()

        with pytest.raises(DomainError):
            session.extend_to(STARTED - timedelta(seconds=1))

    def test_a_naive_moment_is_read_as_utc_rather_than_refused(self) -> None:
        session = a_session()

        session.extend_to(LATER.replace(tzinfo=None))

        assert session.end_time == LATER


class TestWhereTheReaderStopped:
    def test_a_reader_paging_back_moves_the_stop_back(self) -> None:
        session = a_session(stopped_at=9)

        session.extend_to(LATER, place=reaching(2))

        assert session.stopped_at == reaching(2)

    def test_a_write_without_a_place_leaves_the_stop(self) -> None:
        session = a_session(stopped_at=9)

        session.extend_to(LATER)

        assert session.stopped_at == reaching(9)


MINIMUM = timedelta(minutes=2)


class TestReadingTimeReachesTheMinimum:
    """A session is kept when its Page Views were on screen for the minimum, however long
    it ran."""

    def test_a_session_whose_page_views_lasted_the_minimum_is_kept(self) -> None:
        session = a_session()
        session.record_page_views([shown(3, seconds=60), shown(4, seconds=60)])

        assert session.reading_time_reaches(MINIMUM, stored_reading_time=timedelta())

    def test_a_session_that_ran_long_with_too_little_on_screen_falls_short(self) -> None:
        session = a_session()
        session.extend_to(LATER)
        session.record_page_views([shown(3, seconds=119.999)])

        assert not session.reading_time_reaches(MINIMUM, stored_reading_time=timedelta())

    def test_the_stored_page_views_time_counts_with_the_new_ones(self) -> None:
        session = a_session()
        session.record_page_views([shown(3, seconds=30)])

        assert session.reading_time_reaches(MINIMUM, stored_reading_time=timedelta(seconds=90))


class TestRefusal:
    """A session is kept when its Page Views were on screen for the minimum, however long
    it ran; otherwise the refusal says why not."""

    def test_a_session_whose_page_views_lasted_exactly_the_minimum_is_kept(self) -> None:
        session = a_session()
        session.record_page_views([shown(3, seconds=60), shown(4, seconds=60)])

        assert session.refusal(MINIMUM) is None

    def test_a_session_that_ran_long_with_too_little_on_screen_is_too_short(self) -> None:
        session = a_session()
        session.extend_to(LATER)
        session.record_page_views([shown(3, seconds=119.999)])

        assert session.refusal(MINIMUM) == Refusal.TOO_SHORT


def growing_from(*page_views: PageView) -> ReadingSession:
    return ReadingSession.from_page_views(
        user_id=UserId(1), book_id=BookId(2), device_id="web", page_views=page_views
    )


def minutes_in(minutes: float) -> datetime:
    return STARTED + timedelta(minutes=minutes)


class TestGrowingSession:
    """A session the Web Reader grows takes its start, end and stop from its Page Views."""

    def test_it_runs_from_the_first_shown_to_the_last_ended_and_stops_at_the_last_shown(
        self,
    ) -> None:
        session = growing_from(
            shown(5, seconds=30, at=minutes_in(3)),
            shown(4, seconds=90, at=minutes_in(1)),
        )

        assert session.start_time == minutes_in(1)
        assert session.end_time == minutes_in(3.5)
        assert session.stopped_at == reaching(5)

    def test_a_session_cannot_be_begun_without_a_page_view(self) -> None:
        with pytest.raises(DomainError):
            growing_from()

    def test_adding_moves_the_end_and_the_stop_to_the_page_views_added(self) -> None:
        session = growing_from(shown(4, seconds=60, at=minutes_in(0)))

        session.add_page_views(
            [shown(2, seconds=60, at=minutes_in(5)), shown(6, seconds=60, at=minutes_in(2))]
        )

        assert session.start_time == minutes_in(0)
        assert session.end_time == minutes_in(6)
        assert session.stopped_at == reaching(2)

    def test_a_page_view_ending_before_the_session_does_leaves_its_end(self) -> None:
        """Two writes' times drift by their network delay, so back-to-back pages can seem
        to overlap; the end never moves back for that."""
        session = growing_from(shown(4, seconds=120, at=minutes_in(0)))

        session.add_page_views([shown(5, seconds=30, at=minutes_in(1))])

        assert session.end_time == minutes_in(2)
        assert session.stopped_at == reaching(5)

    def test_a_page_view_shown_before_the_session_started_is_refused(self) -> None:
        session = growing_from(shown(4, seconds=60, at=minutes_in(10)))

        with pytest.raises(DomainError):
            session.add_page_views([shown(3, seconds=60, at=minutes_in(9))])
