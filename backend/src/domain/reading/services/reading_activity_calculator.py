"""Domain service turning Reading Sessions into a year of daily activity.

The calendar grid the reader sees has a square for each day with a Reading Session,
coloured by how much was read on it.
Every rule that decides a square's colour lives here: which 365 days the grid
covers, and where the four shades divide. A day's number is the standard pages
read on it.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta, tzinfo
from statistics import median

from src.domain.reading.services.read_text import standard_pages
from src.domain.reading.services.reading_session_contribution import (
    ReadingSessionContribution,
    day_in,
)

ACTIVITY_WINDOW_DAYS = 365
"""Days the grid covers, the last one included."""

MAX_LEVEL = 4
"""Shades a day can be coloured, above the uncoloured level 0."""


@dataclass(frozen=True)
class ActivityDay:
    """One coloured square: a day, the standard pages read on it, and how dark it is."""

    day: date
    pages: int
    level: int


@dataclass(frozen=True)
class ReadingActivity:
    """The reading, day by day, over the window the grid shows.

    ``days`` carries only the days with a Reading Session, oldest first. The
    window is ``window_start``..``window_end`` regardless, so the grid spans a
    full year whether there was reading on three days or three hundred.
    """

    window_start: date
    window_end: date
    days: tuple[ActivityDay, ...]


class ReadingActivityCalculator:
    """Computes the daily activity grid for whatever reading it is handed.

    The shades divide at multiples of the typical day of *that* reading, so a
    dense book nobody gets through quickly still shows its good days as good
    days. Which reading a grid covers is the caller's to decide -- one book's
    Reading Sessions, or a whole library's.
    """

    def calculate(
        self,
        contributions: Sequence[ReadingSessionContribution],
        today: date,
        zone: tzinfo,
    ) -> ReadingActivity | None:
        """Lay the reading out over the window the grid shows.

        ``today`` is the reader's own today, in ``zone`` -- passed in rather
        than read from the clock, so the window a test asserts on is the window
        it asked for.

        Every day with a Reading Session in the window gets a square, however few
        pages it read. Returns ``None`` when there is no Reading Session in the window.
        """
        if not contributions:
            return None

        window_end = self._window_end(contributions, today, zone)
        window_start = window_end - timedelta(days=ACTIVITY_WINDOW_DAYS - 1)

        # Narrowed before anything is measured, so that the shades are decided
        # by the days the reader will actually see.
        drawn = [
            contribution
            for contribution in contributions
            if window_start <= day_in(contribution.start_time, zone) <= window_end
        ]
        if not drawn:
            return None

        pages_by_day = self._daily_pages(drawn, zone)
        days_with_pages = [pages for pages in pages_by_day.values() if pages > 0]
        typical = median(days_with_pages or [0])
        days = tuple(
            ActivityDay(day=day, pages=pages, level=self._level(pages, typical))
            for day, pages in sorted(pages_by_day.items())
        )
        return ReadingActivity(
            window_start=window_start,
            window_end=window_end,
            days=days,
        )

    def _window_end(
        self, contributions: Sequence[ReadingSessionContribution], today: date, zone: tzinfo
    ) -> date:
        """The last day of the window.

        Today, unless the book was last read longer ago than the window is
        wide -- so an active book's grid ends on the reader's own today and an
        unread fortnight shows as the gap it is, while a book left two years
        ago still ends on the day its final Reading Session ended rather than
        showing a year of nothing.

        A Reading Session dated in the future never moves the window. A device with a
        reset clock can date one years ahead, and ending the window there would
        carry it off and leave every real reading day outside; such a Reading
        Session is simply not drawn.
        """
        last_day = max(day_in(contribution.end_time, zone) for contribution in contributions)
        return last_day if last_day < today - timedelta(days=ACTIVITY_WINDOW_DAYS - 1) else today

    def _daily_pages(
        self, contributions: Sequence[ReadingSessionContribution], zone: tzinfo
    ) -> dict[date, int]:
        """Add each Reading Session up onto the day it began, in characters, then count pages.

        A Reading Session that runs past midnight counts wholly towards the day the
        reader sat down, which is the day they would say they read on.
        """
        characters: dict[date, int] = {}
        for contribution in contributions:
            day = day_in(contribution.start_time, zone)
            characters[day] = characters.get(day, 0) + contribution.characters_read
        return {day: standard_pages(total) for day, total in characters.items()}

    def _level(self, pages: int, typical: float) -> int:
        """Which of the four shades a day earns, against this book's typical day.

        The yardstick is the median rather than the mean so that one all-day
        binge cannot flatten a year of ordinary reading into a single shade,
        and so that a book read on one day alone comes out mid-scale rather
        than at either extreme. It is taken over the days that read any pages;
        a day of no pages still earns the lightest shade.
        """
        if pages <= 0.5 * typical:
            return 1
        if pages <= typical:
            return 2
        if pages <= 1.5 * typical:
            return 3
        return MAX_LEVEL
