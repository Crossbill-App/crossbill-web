"""Tests for the statistics shown beside the library-wide activity grid."""

from datetime import UTC, date, datetime, timedelta, tzinfo

import pytest

from src.domain.common.value_objects.ids import BookId
from src.domain.reading.services.library_reading_activity_calculator import (
    LibraryReadingActivity,
    LibraryReadingActivityCalculator,
)
from src.domain.reading.services.library_reading_statistics_calculator import (
    LibraryReadingStatistics,
    LibraryReadingStatisticsCalculator,
)
from src.domain.reading.services.read_text import STANDARD_PAGE_CHARACTERS
from src.domain.reading.services.reading_activity_calculator import ReadingActivityCalculator
from src.domain.reading.services.reading_session_contribution import ReadingSessionContribution

DUNE = BookId(1)
EMMA = BookId(2)

TODAY = date(2024, 6, 1)


@pytest.fixture
def calculator() -> LibraryReadingStatisticsCalculator:
    return LibraryReadingStatisticsCalculator()


def session(
    day: date, minutes: int = 30, pages: int = 10, hour: int = 20
) -> ReadingSessionContribution:
    """A session on ``day`` that read ``pages`` standard pages."""
    start = datetime(day.year, day.month, day.day, hour, 0, tzinfo=UTC)
    return ReadingSessionContribution(
        start_time=start,
        end_time=start + timedelta(minutes=minutes),
        reading_time=timedelta(minutes=minutes),
        characters_read=pages * STANDARD_PAGE_CHARACTERS,
    )


def grid(
    contributions_by_book: dict[BookId, list[ReadingSessionContribution]],
    today: date = TODAY,
    zone: tzinfo = UTC,
) -> LibraryReadingActivity:
    """The grid the statistics are counted against, drawn by the service that owns it."""
    activity = LibraryReadingActivityCalculator(ReadingActivityCalculator()).calculate(
        contributions_by_book, today, zone
    )
    assert activity is not None
    return activity


def statistics_for(
    calculator: LibraryReadingStatisticsCalculator,
    contributions_by_book: dict[BookId, list[ReadingSessionContribution]],
    today: date = TODAY,
    zone: tzinfo = UTC,
) -> LibraryReadingStatistics:
    return calculator.calculate(
        contributions_by_book, grid(contributions_by_book, today, zone), today, zone
    )


def test_a_streak_runs_back_from_today(calculator: LibraryReadingStatisticsCalculator) -> None:
    statistics = statistics_for(
        calculator,
        {DUNE: [session(TODAY - timedelta(days=days)) for days in (0, 1, 2, 4)]},
    )

    assert statistics.streak_days == 3


def test_a_gap_of_two_days_ends_the_streak(calculator: LibraryReadingStatisticsCalculator) -> None:
    statistics = statistics_for(
        calculator,
        {DUNE: [session(TODAY - timedelta(days=days)) for days in (2, 3, 4)]},
    )

    assert statistics.streak_days == 0


def test_days_and_books_count_what_the_grid_drew(
    calculator: LibraryReadingStatisticsCalculator,
) -> None:
    statistics = statistics_for(
        calculator,
        {
            DUNE: [session(date(2024, 5, 30)), session(date(2024, 5, 31))],
            EMMA: [session(date(2024, 5, 31), hour=9)],
        },
    )

    assert statistics.days_read == 2
    assert statistics.books_read == 2


def test_the_last_read_day_of_reading_left_long_ago_is_the_last_day_of_the_window(
    calculator: LibraryReadingStatisticsCalculator,
) -> None:
    contributions = {DUNE: [session(date(2021, 3, 1), minutes=90, hour=23)]}

    statistics = statistics_for(calculator, contributions)

    assert statistics.last_read_day == date(2021, 3, 2)
    assert statistics.last_read_day == grid(contributions).window_end


def test_a_session_ending_after_today_leaves_the_last_read_day_at_today(
    calculator: LibraryReadingStatisticsCalculator,
) -> None:
    statistics = statistics_for(calculator, {DUNE: [session(TODAY, minutes=90, hour=23)]})

    assert statistics.last_read_day == TODAY


def test_the_last_read_day_is_the_day_the_latest_session_ended(
    calculator: LibraryReadingStatisticsCalculator,
) -> None:
    past_midnight = session(date(2024, 5, 30), minutes=90, hour=23)

    statistics = statistics_for(calculator, {DUNE: [session(date(2024, 5, 29)), past_midnight]})

    assert statistics.last_read_day == date(2024, 5, 31)
