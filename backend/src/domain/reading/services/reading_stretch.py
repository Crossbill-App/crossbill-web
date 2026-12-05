"""What one reading session contributes to the numbers computed from it.

Its own module because both ``ReadingStatisticsCalculator`` and
``ReadingActivityCalculator`` are fed the same stretches and must bucket them
onto the same calendar days; leaving this in either service would make the two
import each other.
"""

from dataclasses import dataclass
from datetime import date, datetime, tzinfo

from src.domain.common.time import as_aware


def moment_in(moment: datetime, zone: tzinfo) -> datetime:
    """A moment as the clock on the reader's wall showed it.

    Two timestamps are only comparable once both have been read this way: the
    stores we load sessions from record UTC, but not all of them say so.
    """
    return as_aware(moment).astimezone(zone)


def day_in(moment: datetime, zone: tzinfo) -> date:
    """The calendar day a moment falls on for a reader in ``zone``."""
    return moment_in(moment, zone).date()


@dataclass(frozen=True)
class ReadingStretch:
    """What one reading session contributes: when it ran, and how much text it read.

    Carries no identity, device or reading position. ``characters_read`` is the
    session's ``ReadText`` in characters, kept unrounded so a day sums before
    it is counted in pages.
    """

    start_time: datetime
    end_time: datetime
    characters_read: int

    @property
    def duration_seconds(self) -> int:
        """How long the stretch ran.

        Never negative: the write side rejects a session that ends before it
        starts, and a legacy row that slipped through should cost the reader a
        wrong total rather than the whole page.
        """
        elapsed = (as_aware(self.end_time) - as_aware(self.start_time)).total_seconds()
        return max(0, round(elapsed))
