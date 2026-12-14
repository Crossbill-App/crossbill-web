"""Domain service turning a library's year of reading into the statistics beside its grid.

Counted over the window the grid spans. The days read are the grid's own days,
so the streak and the squares always agree.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta, tzinfo

from src.domain.common.value_objects.ids import BookId
from src.domain.reading.services.library_reading_activity_calculator import (
    LibraryReadingActivity,
)
from src.domain.reading.services.reading_session_contribution import (
    ReadingSessionContribution,
    day_in,
    reading_seconds,
)


@dataclass(frozen=True)
class LibraryReadingStatistics:
    """What the year on the grid adds up to.

    Never ``None``: computed only for a reader who has a grid, which takes a
    Reading Session inside the window.
    """

    last_read_day: date
    reading_seconds_today: int
    total_reading_seconds: int
    streak_days: int
    days_read: int
    books_read: int


class LibraryReadingStatisticsCalculator:
    """Computes the statistics shown beside a library's activity grid."""

    def calculate(
        self,
        contributions_by_book: Mapping[BookId, Sequence[ReadingSessionContribution]],
        activity: LibraryReadingActivity,
        today: date,
        zone: tzinfo,
    ) -> LibraryReadingStatistics:
        """Sum up the year ``activity`` spans, as a reader in ``zone`` counts it.

        Takes every Reading Session the reader has, window or not, and narrows to the
        window here so the statistics cover the year the grid was drawn over.
        """
        read = self._within_window(contributions_by_book, activity, zone)
        read_on = {day.day for day in activity.days}

        return LibraryReadingStatistics(
            last_read_day=self._last_read_day(self._all(read), activity, zone),
            reading_seconds_today=reading_seconds(
                contribution
                for contribution in self._all(read)
                if day_in(contribution.start_time, zone) == today
            ),
            total_reading_seconds=reading_seconds(self._all(read)),
            streak_days=self._streak(read_on, today),
            days_read=len(read_on),
            books_read=len({book_id for day in activity.days for book_id in day.book_ids}),
        )

    def _within_window(
        self,
        contributions_by_book: Mapping[BookId, Sequence[ReadingSessionContribution]],
        activity: LibraryReadingActivity,
        zone: tzinfo,
    ) -> dict[BookId, list[ReadingSessionContribution]]:
        within = {
            book_id: [
                contribution
                for contribution in contributions
                if activity.window_start
                <= day_in(contribution.start_time, zone)
                <= activity.window_end
            ]
            for book_id, contributions in contributions_by_book.items()
        }
        return {
            book_id: contributions for book_id, contributions in within.items() if contributions
        }

    def _last_read_day(
        self,
        read: Sequence[ReadingSessionContribution],
        activity: LibraryReadingActivity,
        zone: tzinfo,
    ) -> date:
        """The day the latest Reading Session ended, never past the window.

        A device with its clock ahead can end a Reading Session after today.
        """
        last_end = max(day_in(contribution.end_time, zone) for contribution in read)
        return min(last_end, activity.window_end)

    def _all(
        self, read: Mapping[BookId, Sequence[ReadingSessionContribution]]
    ) -> list[ReadingSessionContribution]:
        return [contribution for contributions in read.values() for contribution in contributions]

    def _streak(self, read_on: set[date], today: date) -> int:
        """Days read in a row, counting back from today.

        A day still going does not break a run, so a today with nothing on it
        starts the count at yesterday.
        """
        day = today if today in read_on else today - timedelta(days=1)

        streak = 0
        while day in read_on:
            streak += 1
            day -= timedelta(days=1)
        return streak
