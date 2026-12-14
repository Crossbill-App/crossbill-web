"""Tests for the reading-statistics domain service."""

from datetime import UTC, date, datetime, timedelta

import pytest

from src.domain.common.value_objects import CharacterOffset
from src.domain.reading.services.reading_activity_calculator import ReadingActivityCalculator
from src.domain.reading.services.reading_session_contribution import ReadingSessionContribution
from src.domain.reading.services.reading_statistics_calculator import (
    ReadingStatisticsCalculator,
)

# Well after every fixture's reading, so the activity grid these tests ignore
# never changes what the numbers they do assert on come out as.
TODAY = date(2024, 6, 1)
BOOK_LENGTH = CharacterOffset(2000)


@pytest.fixture
def calculator() -> ReadingStatisticsCalculator:
    return ReadingStatisticsCalculator(activity_calculator=ReadingActivityCalculator())


def contribution(start: datetime, minutes: int) -> ReadingSessionContribution:
    """What a Reading Session that ran for ``minutes`` from ``start`` contributes."""
    return ReadingSessionContribution(
        start_time=start,
        end_time=start + timedelta(minutes=minutes),
        reading_time=timedelta(minutes=minutes),
        characters_read=0,
    )


def test_the_reading_ends_when_the_last_reading_session_ends_not_when_the_last_one_starts(
    calculator: ReadingStatisticsCalculator,
) -> None:
    """Sessions from two devices can overlap, and the later start can end first."""
    long_one = contribution(datetime(2024, 1, 1, 20, 0, tzinfo=UTC), minutes=120)
    short_one = contribution(datetime(2024, 1, 1, 21, 0, tzinfo=UTC), minutes=10)

    statistics = calculator.calculate([long_one, short_one], None, BOOK_LENGTH, TODAY, UTC)

    assert statistics.first_reading_session_start == datetime(2024, 1, 1, 20, 0, tzinfo=UTC)
    assert statistics.last_reading_session_end == datetime(2024, 1, 1, 22, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("latest_reading_offset", "total_characters", "expected"),
    [
        (0, 2000, 0),
        (500, 2000, 25),
        (1990, 2000, 100),  # 99.5% rounds up to a book all but finished
        (2500, 2000, 100),  # past the end is still finished, never 125%
    ],
)
def test_progress_is_the_share_of_the_books_text_read(
    calculator: ReadingStatisticsCalculator,
    latest_reading_offset: int,
    total_characters: int,
    expected: int,
) -> None:
    statistics = calculator.calculate(
        [], CharacterOffset(latest_reading_offset), CharacterOffset(total_characters), TODAY, UTC
    )

    assert statistics.progress_percent == expected


@pytest.mark.parametrize(
    ("latest_reading_offset", "total_characters"),
    [
        (None, BOOK_LENGTH),
        (CharacterOffset(0), CharacterOffset(0)),
    ],
)
def test_progress_is_unknown_without_a_latest_reading_offset_or_in_a_book_of_no_text(
    calculator: ReadingStatisticsCalculator,
    latest_reading_offset: CharacterOffset | None,
    total_characters: CharacterOffset,
) -> None:
    statistics = calculator.calculate([], latest_reading_offset, total_characters, TODAY, UTC)

    assert statistics.progress_percent is None
