"""What one Reading Session contributes to the statistics computed from it.

Its own module because both ``ReadingStatisticsCalculator`` and
``ReadingActivityCalculator`` are fed the same contributions and must bucket them
onto the same calendar days; leaving this in either service would make the two
import each other.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, tzinfo

from src.domain.common.time import as_aware


def moment_in(moment: datetime, zone: tzinfo) -> datetime:
    """A moment as the clock on the reader's wall showed it.

    Two timestamps are only comparable once both have been read this way: the
    stores we load Reading Sessions from record UTC, but not all of them say so.
    """
    return as_aware(moment).astimezone(zone)


def day_in(moment: datetime, zone: tzinfo) -> date:
    """The calendar day a moment falls on for a reader in ``zone``."""
    return moment_in(moment, zone).date()


@dataclass(frozen=True)
class ReadingSessionContribution:
    """What one Reading Session contributes: when it ran, how long its pages were on
    screen, and how much text it read.

    Carries no identity, device or reading position. ``characters_read`` is the
    Reading Session's ``ReadText`` in characters, kept unrounded so a day sums before it is
    counted in pages.
    """

    start_time: datetime
    end_time: datetime
    reading_time: timedelta
    characters_read: int


def reading_seconds(contributions: Iterable[ReadingSessionContribution]) -> int:
    """The contributions' Reading Time summed, in whole seconds."""
    return round(
        sum(
            (contribution.reading_time for contribution in contributions), timedelta()
        ).total_seconds()
    )
