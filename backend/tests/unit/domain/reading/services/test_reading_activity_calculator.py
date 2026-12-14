"""Tests for the reading-activity domain service."""

from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from src.domain.reading.services.read_text import STANDARD_PAGE_CHARACTERS
from src.domain.reading.services.reading_activity_calculator import ReadingActivityCalculator
from src.domain.reading.services.reading_session_contribution import ReadingSessionContribution

HELSINKI = ZoneInfo("Europe/Helsinki")

# Every fixture below is read in March 2024, so a today in June 2024 is inside
# the window for some tests and a today in 2026 is outside it for others.
RECENTLY = date(2024, 6, 1)
YEARS_LATER = date(2026, 6, 1)


@pytest.fixture
def calculator() -> ReadingActivityCalculator:
    return ReadingActivityCalculator()


def paged(day: date, pages: int, minutes: int = 20) -> ReadingSessionContribution:
    """A session on ``day`` that read ``pages`` standard pages."""
    return read_at(datetime(day.year, day.month, day.day, 20, 0, tzinfo=UTC), pages, minutes)


def read_at(start: datetime, pages: float, minutes: int = 20) -> ReadingSessionContribution:
    return ReadingSessionContribution(
        start_time=start,
        end_time=start + timedelta(minutes=minutes),
        reading_time=timedelta(minutes=minutes),
        characters_read=round(pages * STANDARD_PAGE_CHARACTERS),
    )


def levels_by_day(
    calculator: ReadingActivityCalculator, contributions: list[ReadingSessionContribution]
) -> dict[date, int]:
    """The grid as ``{day: level}``, for tests that only care about the colours."""
    activity = calculator.calculate(contributions, RECENTLY, UTC)
    assert activity is not None
    return {day.day: day.level for day in activity.days}


def test_a_book_with_no_reading_sessions_has_no_grid(calculator: ReadingActivityCalculator) -> None:
    assert calculator.calculate([], RECENTLY, UTC) is None


def test_a_day_counts_the_standard_pages_read_on_it(
    calculator: ReadingActivityCalculator,
) -> None:
    activity = calculator.calculate(
        [paged(date(2024, 3, 1), pages=10), paged(date(2024, 3, 2), pages=30)],
        RECENTLY,
        UTC,
    )

    assert activity is not None
    assert [day.pages for day in activity.days] == [10, 30]


def test_reading_sessions_on_one_day_are_added_together(
    calculator: ReadingActivityCalculator,
) -> None:
    morning = read_at(datetime(2024, 3, 1, 8, 0, tzinfo=UTC), pages=12)
    evening = read_at(datetime(2024, 3, 1, 20, 0, tzinfo=UTC), pages=8)

    activity = calculator.calculate([morning, evening], RECENTLY, UTC)

    assert activity is not None
    assert [(day.day, day.pages) for day in activity.days] == [(date(2024, 3, 1), 20)]


def test_a_day_is_the_readers_own_day(calculator: ReadingActivityCalculator) -> None:
    """00:15 and 07:00 on 16 March in Helsinki are 15 and 16 March in UTC."""
    contributions = [
        read_at(datetime(2024, 3, 15, 22, 15, tzinfo=UTC), pages=20),
        read_at(datetime(2024, 3, 16, 5, 0, tzinfo=UTC), pages=20),
    ]

    in_utc = calculator.calculate(contributions, RECENTLY, UTC)
    in_helsinki = calculator.calculate(contributions, RECENTLY, HELSINKI)

    assert in_utc is not None
    assert in_helsinki is not None
    assert [(day.day, day.pages) for day in in_utc.days] == [
        (date(2024, 3, 15), 20),
        (date(2024, 3, 16), 20),
    ]
    assert [(day.day, day.pages) for day in in_helsinki.days] == [(date(2024, 3, 16), 40)]


def test_a_reading_session_running_past_midnight_counts_on_the_day_it_began(
    calculator: ReadingActivityCalculator,
) -> None:
    late = read_at(datetime(2024, 3, 1, 23, 30, tzinfo=UTC), pages=25, minutes=90)

    activity = calculator.calculate([late], RECENTLY, UTC)

    assert activity is not None
    assert [day.day for day in activity.days] == [date(2024, 3, 1)]


def test_characters_are_summed_before_they_are_rounded_to_pages(
    calculator: ReadingActivityCalculator,
) -> None:
    """Two short Reading Sessions make a page between them, not nothing twice over."""
    contributions = [
        read_at(datetime(2024, 3, 1, 8, 0, tzinfo=UTC), pages=0.4),
        read_at(datetime(2024, 3, 1, 9, 0, tzinfo=UTC), pages=0.4),
    ]

    activity = calculator.calculate(contributions, RECENTLY, UTC)

    assert activity is not None
    assert [day.pages for day in activity.days] == [1]


def test_the_shades_divide_at_multiples_of_this_books_typical_day(
    calculator: ReadingActivityCalculator,
) -> None:
    """The median of these is 17.5, so the cuts fall at 8.75, 17.5 and 26.25.

    The 400-page day is the point of the fixture. Against the mean, which is 65
    here, all six ordinary days would come out on the palest shade; against the
    median they keep the three shades that tell them apart.
    """
    pages = [3, 8, 12, 15, 20, 22, 40, 400]
    contributions = [
        paged(date(2024, 3, day), pages=count) for day, count in enumerate(pages, start=1)
    ]

    levels = levels_by_day(calculator, contributions)

    assert list(levels.values()) == [1, 1, 2, 2, 3, 3, 4, 4]


def test_days_that_read_the_same_get_the_same_shade(
    calculator: ReadingActivityCalculator,
) -> None:
    pages = [20, 20, 20, 25]
    contributions = [
        paged(date(2024, 3, day), pages=count) for day, count in enumerate(pages, start=1)
    ]

    levels = list(levels_by_day(calculator, contributions).values())

    assert levels[0] == levels[1] == levels[2]


def test_a_book_read_on_one_day_alone_comes_out_mid_scale(
    calculator: ReadingActivityCalculator,
) -> None:
    """Neither the darkest shade, which would overstate it, nor the palest."""
    levels = levels_by_day(calculator, [paged(date(2024, 3, 1), pages=60)])

    assert list(levels.values()) == [2]


def test_a_day_read_under_half_a_page_still_gets_the_lightest_square(
    calculator: ReadingActivityCalculator,
) -> None:
    """A day with a session is a day read, so the grid agrees with the streak."""
    contributions = [
        paged(date(2024, 3, 1), pages=20),
        read_at(datetime(2024, 3, 2, 20, 0, tzinfo=UTC), pages=0.3, minutes=55),
    ]

    activity = calculator.calculate(contributions, RECENTLY, UTC)

    assert activity is not None
    assert [(day.day, day.pages, day.level) for day in activity.days] == [
        (date(2024, 3, 1), 20, 2),
        (date(2024, 3, 2), 0, 1),
    ]


def test_days_of_no_pages_leave_the_shades_to_the_days_that_read_some(
    calculator: ReadingActivityCalculator,
) -> None:
    """10 and 30 pages: a median of 20, so cuts at 10, 20 and 30, whatever the empty days."""
    contributions = [
        *[paged(date(2024, 3, day), pages=0) for day in (1, 2, 3, 4, 5)],
        paged(date(2024, 3, 6), pages=10),
        paged(date(2024, 3, 7), pages=30),
    ]

    levels = levels_by_day(calculator, contributions)

    assert list(levels.values()) == [1, 1, 1, 1, 1, 1, 3]


def test_a_book_whose_every_day_read_no_pages_still_draws_its_days(
    calculator: ReadingActivityCalculator,
) -> None:
    activity = calculator.calculate(
        [paged(date(2024, 3, 1), pages=0), paged(date(2024, 3, 3), pages=0)], RECENTLY, UTC
    )

    assert activity is not None
    assert [(day.day, day.pages, day.level) for day in activity.days] == [
        (date(2024, 3, 1), 0, 1),
        (date(2024, 3, 3), 0, 1),
    ]


def test_the_window_ends_today_for_a_book_read_within_the_year(
    calculator: ReadingActivityCalculator,
) -> None:
    """So an unread fortnight shows as the gap it is, rather than being cropped away."""
    activity = calculator.calculate([paged(date(2024, 3, 1), pages=20)], RECENTLY, UTC)

    assert activity is not None
    assert activity.window_end == RECENTLY
    assert activity.window_start == date(2023, 6, 3)


def test_the_window_ends_on_the_last_reading_session_for_a_book_left_long_ago(
    calculator: ReadingActivityCalculator,
) -> None:
    """Ending the window on today would render a year of nothing."""
    activity = calculator.calculate([paged(date(2024, 3, 1), pages=20)], YEARS_LATER, UTC)

    assert activity is not None
    assert activity.window_end == date(2024, 3, 1)
    assert activity.window_start == date(2023, 3, 3)


def test_the_window_of_a_book_left_long_ago_ends_on_the_day_its_last_session_ended(
    calculator: ReadingActivityCalculator,
) -> None:
    past_midnight = read_at(datetime(2024, 3, 1, 23, 0, tzinfo=UTC), pages=20, minutes=90)

    activity = calculator.calculate([past_midnight], YEARS_LATER, UTC)

    assert activity is not None
    assert activity.window_end == date(2024, 3, 2)


def test_a_reading_session_dated_in_the_future_does_not_move_the_window(
    calculator: ReadingActivityCalculator,
) -> None:
    """A device with a reset clock must not carry the grid off after it.

    Ending the window on the future day would put it years ahead and leave
    every real reading day outside it -- the reader would lose the whole grid
    to one bad timestamp.
    """
    real = [paged(date(2024, 5, d), pages=20) for d in range(1, 6)]
    skewed = paged(date(2027, 1, 1), pages=5)

    activity = calculator.calculate([*real, skewed], RECENTLY, UTC)

    assert activity is not None
    assert activity.window_end == RECENTLY
    assert [day.day for day in activity.days] == [date(2024, 5, d) for d in range(1, 6)]


def test_a_book_read_only_in_the_future_has_no_grid(
    calculator: ReadingActivityCalculator,
) -> None:
    """Nothing to draw: the one session is not reading that has happened."""
    assert calculator.calculate([paged(date(2027, 1, 1), pages=20)], RECENTLY, UTC) is None


def test_reading_older_than_the_window_is_left_off_the_grid(
    calculator: ReadingActivityCalculator,
) -> None:
    contributions = [
        paged(date(2022, 3, 1), pages=500),
        paged(date(2024, 3, 1), pages=20),
        paged(date(2024, 3, 2), pages=30),
    ]

    activity = calculator.calculate(contributions, RECENTLY, UTC)

    assert activity is not None
    assert [day.day for day in activity.days] == [date(2024, 3, 1), date(2024, 3, 2)]
