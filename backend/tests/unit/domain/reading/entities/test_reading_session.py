"""What extending an ongoing session carries forward and what it refuses.

A session synced from an e-reader arrives complete; only a reader reporting its
position as it goes extends one, and no endpoint does that yet.
"""

from datetime import UTC, datetime, timedelta

import pytest

from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import BookId, CharacterOffset, UserId, XPoint, XPointRange
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.value_objects.session_offsets import ReadingPlace, SessionOffsets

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
    xpoints: XPointRange | None = None,
    offsets: SessionOffsets | None = None,
) -> ReadingSession:
    return ReadingSession.create(
        user_id=UserId(1),
        book_id=BookId(2),
        start_time=STARTED,
        end_time=STARTED,
        start_page=start_page,
        end_page=end_page,
        xpoints=xpoints,
        offsets=offsets,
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
    return a_session(
        xpoints=XPointRange(start=a_page(start), end=a_page(end)),
        offsets=SessionOffsets(start=offset_of(start), end=offset_of(end)),
    )


class TestTheRange:
    def test_the_range_grows_to_where_the_reader_now_is(self) -> None:
        session = ranged(1, 2)

        session.extend_to(LATER, place=reaching(9))

        assert session.xpoints == XPointRange(start=a_page(1), end=a_page(9))
        assert session.offsets == SessionOffsets(start=offset_of(1), end=offset_of(9))

    def test_a_reader_paging_back_past_where_the_sitting_opened_leaves_the_range(self) -> None:
        session = ranged(4, 9)

        session.extend_to(LATER, place=reaching(2))

        assert session.xpoints == XPointRange(start=a_page(4), end=a_page(9))
        assert session.offsets == SessionOffsets(start=offset_of(4), end=offset_of(9))

    def test_a_reader_paging_back_within_the_sitting_leaves_the_range(self) -> None:
        """The ordinary page-back, and the one a range built from the start would lose."""
        session = ranged(1, 9)

        session.extend_to(LATER, place=reaching(5))

        assert session.xpoints == XPointRange(start=a_page(1), end=a_page(9))
        assert session.offsets == SessionOffsets(start=offset_of(1), end=offset_of(9))

    def test_a_place_without_an_offset_leaves_the_range(self) -> None:
        session = ranged(1, 2)

        session.extend_to(LATER, place=ReadingPlace(a_page(9), offset=None))

        assert session.xpoints == XPointRange(start=a_page(1), end=a_page(2))
        assert session.offsets == SessionOffsets(start=offset_of(1), end=offset_of(2))

    def test_a_session_without_offsets_leaves_its_range(self) -> None:
        session = a_session(xpoints=XPointRange(start=a_page(1), end=a_page(2)))

        session.extend_to(LATER, place=reaching(9))

        assert session.xpoints == XPointRange(start=a_page(1), end=a_page(2))
        assert session.offsets is None

    def test_a_session_with_no_range_yet_gains_none(self) -> None:
        """There is no start to range from; the session's first write is what carries one."""
        session = a_session()

        session.extend_to(LATER, place=reaching(9))

        assert session.xpoints is None


MINIMUM = timedelta(minutes=2)


def between(start: int, end: int) -> SessionOffsets:
    return SessionOffsets(start=CharacterOffset(start), end=CharacterOffset(end))


class TestWorthKeepingWithOffsets:
    """A session placed in the book went somewhere when its two offsets differ."""

    def test_offsets_that_moved_are_kept_whatever_the_pages_say(self) -> None:
        session = a_session(start_page=3, end_page=3, offsets=between(100, 400))
        session.extend_to(LATER)

        assert session.is_worth_keeping(MINIMUM)

    def test_ending_behind_where_it_began_is_moving(self) -> None:
        session = a_session(offsets=between(400, 100))
        session.extend_to(LATER)

        assert session.is_worth_keeping(MINIMUM)

    def test_offsets_that_stayed_put_are_not_kept_whatever_else_moved(self) -> None:
        """An image has no text, so it shares its offset with the paragraph after it."""
        session = a_session(
            start_page=3,
            end_page=9,
            xpoints=XPointRange(
                start=XPoint.parse("/body/DocFragment[1]/body/div[1]/img"),
                end=XPoint.parse("/body/DocFragment[1]/body/div[1]/p[1]"),
            ),
            offsets=between(250, 250),
        )
        session.extend_to(LATER)

        assert not session.is_worth_keeping(MINIMUM)

    def test_a_session_shorter_than_the_minimum_is_not_kept(self) -> None:
        session = a_session(offsets=between(100, 400))
        session.extend_to(STARTED + MINIMUM - timedelta(seconds=1))

        assert not session.is_worth_keeping(MINIMUM)


class TestWorthKeepingWithoutOffsets:
    """A session whose ends name no place in the book is judged on its xpoints and pages."""

    def test_a_range_that_moved_is_kept(self) -> None:
        session = a_session(xpoints=XPointRange(start=a_page(1), end=a_page(2)))
        session.extend_to(LATER)

        assert session.is_worth_keeping(MINIMUM)

    def test_pages_that_moved_are_kept(self) -> None:
        session = a_session(start_page=3, end_page=3)
        session.extend_to(LATER, page=4)

        assert session.is_worth_keeping(MINIMUM)

    def test_a_session_that_moved_neither_is_not_kept(self) -> None:
        session = a_session(start_page=3, end_page=3, xpoints=XPointRange(a_page(1), a_page(1)))
        session.extend_to(LATER, place=reaching(1), page=3)

        assert not session.is_worth_keeping(MINIMUM)
