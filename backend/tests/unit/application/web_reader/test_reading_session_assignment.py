"""Which Reading Session each Page View the Web Reader sends is assigned to, by its time alone."""

from collections.abc import Sequence
from datetime import UTC, datetime, timedelta

from src.application.web_reader.services.reading_session_assigner import assign
from src.domain.common.value_objects import (
    BookId,
    CharacterOffset,
    CharacterRange,
    Placement,
    UserId,
    XPoint,
    XPointRange,
)
from src.domain.reading.entities.reading_session import ReadingSession
from src.domain.reading.value_objects.page_view import PageView

STARTED = datetime(2026, 3, 1, 9, 0, tzinfo=UTC)
IDLE_GAP = timedelta(minutes=30)


def shown(at_minute: float, minutes: float = 1) -> PageView:
    """A Page View shown ``at_minute`` minutes after ``STARTED``, for ``minutes``."""
    page = round(at_minute)
    return PageView(
        placement=Placement(
            xpoints=XPointRange(
                XPoint.parse(f"/body/DocFragment[1]/body/p[{page + 1}]"),
                XPoint.parse(f"/body/DocFragment[1]/body/p[{page + 2}]"),
            ),
            offsets=CharacterRange(CharacterOffset(page * 100), CharacterOffset(page * 100 + 100)),
        ),
        shown_at=STARTED + timedelta(minutes=at_minute),
        duration_ms=round(minutes * 60_000),
    )


def session_of(*page_views: PageView) -> ReadingSession:
    return ReadingSession.begin(UserId(1), BookId(2), "web", page_views)


def minutes_of(page_views: Sequence[PageView]) -> list[float]:
    return [(page_view.shown_at - STARTED) / timedelta(minutes=1) for page_view in page_views]


def test_with_no_reading_session_the_page_views_begin_one() -> None:
    assignment = assign(None, [shown(0), shown(1)], IDLE_GAP)

    assert assignment.extending == ()
    assert [minutes_of(group) for group in assignment.new_reading_sessions] == [[0, 1]]


def test_a_page_view_within_the_idle_gap_of_the_latest_reading_session_extends_it() -> None:
    latest = session_of(shown(0))  # ends at minute 1

    assignment = assign(latest, [shown(31)], IDLE_GAP)

    assert minutes_of(assignment.extending) == [31]
    assert assignment.new_reading_sessions == ()


def test_a_page_view_past_the_idle_gap_begins_a_new_reading_session() -> None:
    latest = session_of(shown(0))  # ends at minute 1

    assignment = assign(latest, [shown(31.5)], IDLE_GAP)

    assert assignment.extending == ()
    assert [minutes_of(group) for group in assignment.new_reading_sessions] == [[31.5]]


def test_page_views_spanning_the_idle_gap_are_split_at_it() -> None:
    """A write held back while the reader was away carries Page Views from both sides."""
    latest = session_of(shown(0))

    assignment = assign(latest, [shown(2), shown(40), shown(41), shown(100)], IDLE_GAP)

    assert minutes_of(assignment.extending) == [2]
    assert [minutes_of(group) for group in assignment.new_reading_sessions] == [[40, 41], [100]]


def test_the_gap_runs_from_where_the_page_views_so_far_end() -> None:
    """Each extending Page View carries the session's end forward, and the gap with it."""
    assignment = assign(None, [shown(0), shown(25), shown(50)], IDLE_GAP)

    assert [minutes_of(group) for group in assignment.new_reading_sessions] == [[0, 25, 50]]


def test_page_views_are_assigned_in_the_order_shown_whatever_order_they_arrive_in() -> None:
    assignment = assign(None, [shown(100), shown(1), shown(0)], IDLE_GAP)

    assert [minutes_of(group) for group in assignment.new_reading_sessions] == [[0, 1], [100]]


def test_a_page_view_shown_before_the_latest_reading_session_started_is_late() -> None:
    latest = session_of(shown(60))

    assignment = assign(latest, [shown(10), shown(61)], IDLE_GAP)

    assert minutes_of(assignment.late) == [10]
    assert minutes_of(assignment.extending) == [61]
    assert assignment.new_reading_sessions == ()
