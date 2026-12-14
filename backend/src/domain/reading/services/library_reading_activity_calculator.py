"""Domain service laying a whole library's reading out on one activity grid.

Books are named by id alone: the titles belong to the ``library`` module's
aggregate, which the domain may not reach into.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, tzinfo

from src.domain.common.value_objects.ids import BookId
from src.domain.reading.services.reading_activity_calculator import ReadingActivityCalculator
from src.domain.reading.services.reading_session_contribution import (
    ReadingSessionContribution,
    day_in,
    moment_in,
)


@dataclass(frozen=True)
class LibraryActivityDay:
    """One coloured square, and the books the reader spent it on."""

    day: date
    pages: int
    level: int
    book_ids: tuple[BookId, ...]


@dataclass(frozen=True)
class LibraryReadingActivity:
    """Every book's reading, day by day, over the window the grid shows."""

    window_start: date
    window_end: date
    days: tuple[LibraryActivityDay, ...]


class LibraryReadingActivityCalculator:
    """Computes the daily activity grid for everything a reader has read."""

    def __init__(self, activity_calculator: ReadingActivityCalculator) -> None:
        self.activity_calculator = activity_calculator

    def calculate(
        self,
        contributions_by_book: Mapping[BookId, Sequence[ReadingSessionContribution]],
        today: date,
        zone: tzinfo,
    ) -> LibraryReadingActivity | None:
        """Lay every book's reading on one grid, as a reader in ``zone`` counts it."""
        activity = self.activity_calculator.calculate(
            [
                contribution
                for contributions in contributions_by_book.values()
                for contribution in contributions
            ],
            today,
            zone,
        )
        if activity is None:
            return None

        read_on = self._books_by_day(contributions_by_book, zone)
        return LibraryReadingActivity(
            window_start=activity.window_start,
            window_end=activity.window_end,
            days=tuple(
                LibraryActivityDay(
                    day=day.day,
                    pages=day.pages,
                    level=day.level,
                    book_ids=read_on[day.day],
                )
                for day in activity.days
            ),
        )

    def _books_by_day(
        self,
        contributions_by_book: Mapping[BookId, Sequence[ReadingSessionContribution]],
        zone: tzinfo,
    ) -> dict[date, tuple[BookId, ...]]:
        # Reading order rather than most-read-first: ranking by how much of
        # each book was read would re-derive what a day's pages are, which is
        # the shared calculator's rule.
        opened: dict[date, dict[BookId, datetime]] = {}
        for book_id, contributions in contributions_by_book.items():
            for contribution in contributions:
                started = moment_in(contribution.start_time, zone)
                first_starts = opened.setdefault(day_in(contribution.start_time, zone), {})
                if book_id not in first_starts or started < first_starts[book_id]:
                    first_starts[book_id] = started

        return {
            day: tuple(sorted(first_starts, key=lambda book: (first_starts[book], book.value)))
            for day, first_starts in opened.items()
        }
