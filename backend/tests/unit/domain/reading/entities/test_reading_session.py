"""What extending an ongoing session carries forward and what it refuses.

A session synced from an e-reader arrives complete; only a reader reporting its
position as it goes extends one, and no endpoint does that yet.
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
from src.domain.reading.value_objects.session_offsets import ReadingPlace

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
LATER = STARTED + timedelta(minutes=10)


def a_page(number: int) -> XPoint:
    return XPoint.parse(f"/body/DocFragment[{number}]/body/div[1]/p[1]")


def offset_of(number: int) -> CharacterOffset:
    return CharacterOffset(number * 100)


def reaching(number: int) -> ReadingPlace:
    return ReadingPlace(a_page(number), offset=offset_of(number))


def a_session(
    start_page: int | None = None,
    end_page: int | None = None,
    began_at: ReadingPlace | None = None,
    stopped_at: ReadingPlace | None = None,
) -> ReadingSession:
    return ReadingSession.create(
        user_id=UserId(1),
        book_id=BookId(2),
        start_time=STARTED,
        end_time=STARTED,
        start_page=start_page,
        end_page=end_page,
        began_at=began_at,
        stopped_at=stopped_at,
    )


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

    def test_the_moment_a_session_started_is_accepted(self) -> None:
        session = a_session()

        session.extend_to(STARTED, page=3)

        assert session.end_page == 3

    def test_a_naive_moment_is_read_as_utc_rather_than_refused(self) -> None:
        session = a_session()

        session.extend_to(LATER.replace(tzinfo=None))

        assert session.end_time == LATER


class TestThePageRange:
    def test_the_end_page_keeps_the_furthest_reached(self) -> None:
        session = a_session(start_page=1, end_page=40)

        session.extend_to(LATER, page=12)

        assert session.end_page == 40

    def test_a_further_page_moves_the_end_page(self) -> None:
        session = a_session(start_page=1, end_page=40)

        session.extend_to(LATER, page=55)

        assert session.end_page == 55

    def test_the_start_page_is_learned_from_the_first_write_that_carries_one(self) -> None:
        session = a_session()

        session.extend_to(LATER, page=12)

        assert session.start_page == 12
        assert session.end_page == 12

    def test_a_later_write_does_not_move_the_start_page(self) -> None:
        session = a_session()
        session.extend_to(LATER, page=12)

        session.extend_to(LATER + timedelta(minutes=1), page=20)

        assert session.start_page == 12
        assert session.end_page == 20


def ranged(start: int, end: int) -> ReadingSession:
    """A session from one page to another, each page 100 characters into the book."""
    return a_session(began_at=reaching(start), stopped_at=reaching(end))


class TestWhereTheReaderStopped:
    def test_the_stop_moves_to_where_the_reader_now_is(self) -> None:
        session = ranged(1, 2)

        session.extend_to(LATER, place=reaching(9))

        assert (session.began_at, session.stopped_at) == (reaching(1), reaching(9))

    def test_a_reader_paging_back_past_where_the_sitting_opened_leaves_the_stop(self) -> None:
        session = ranged(4, 9)

        session.extend_to(LATER, place=reaching(2))

        assert (session.began_at, session.stopped_at) == (reaching(4), reaching(9))

    def test_a_reader_paging_back_within_the_sitting_leaves_the_stop(self) -> None:
        session = ranged(1, 9)

        session.extend_to(LATER, place=reaching(5))

        assert (session.began_at, session.stopped_at) == (reaching(1), reaching(9))

    def test_a_session_with_no_stop_yet_gains_none(self) -> None:
        """The session's first write is what carries one."""
        session = a_session()

        session.extend_to(LATER, place=reaching(9))

        assert session.stopped_at is None


MINIMUM = timedelta(minutes=2)


def shown(number: int) -> PageView:
    """A screen of the page ``number``, shown at the session's start."""
    return PageView(
        xpoints=XPointRange(start=a_page(number), end=a_page(number + 1)),
        offsets=CharacterRange(offset_of(number), offset_of(number + 1)),
        shown_at=STARTED,
        duration_ms=30_000,
    )


class TestWorthKeeping:
    """A session is kept when it lasted the minimum and has a Page View the book placed."""

    def test_a_session_that_lasted_with_a_page_view_is_kept(self) -> None:
        session = a_session()
        session.extend_to(LATER)
        session.record_page_views([shown(3)])

        assert session.refusal(MINIMUM) is None

    def test_where_it_began_and_stopped_and_its_pages_do_not_matter(self) -> None:
        session = a_session(start_page=3, end_page=3, began_at=reaching(2), stopped_at=reaching(2))
        session.extend_to(LATER)
        session.record_page_views([shown(5), shown(1)])

        assert session.refusal(MINIMUM) is None

    def test_a_session_shorter_than_the_minimum_is_refused_whatever_it_showed(self) -> None:
        session = a_session()
        session.extend_to(STARTED + MINIMUM - timedelta(seconds=1))
        session.record_page_views([shown(3)])

        assert session.refusal(MINIMUM) is Refusal.TOO_SHORT

    def test_a_session_without_a_page_view_is_refused(self) -> None:
        session = a_session(began_at=reaching(1), stopped_at=reaching(9))
        session.extend_to(LATER)

        assert session.refusal(MINIMUM) is Refusal.NO_PAGE_VIEW
