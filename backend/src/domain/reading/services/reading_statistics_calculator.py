"""Domain service turning a book's Reading Sessions into the statistics a reader sees."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime, tzinfo

from src.domain.common.value_objects import CharacterOffset
from src.domain.reading.services.reading_activity_calculator import (
    ReadingActivity,
    ReadingActivityCalculator,
)
from src.domain.reading.services.reading_session_contribution import (
    ReadingSessionContribution,
    day_in,
    reading_seconds,
)


@dataclass(frozen=True)
class ReadingStatistics:
    """What a book's Reading Sessions add up to.

    Every field is ``None`` when there is nothing to compute it from, rather
    than zero: a book nobody has opened has no average Reading Session, one with no
    Latest Reading Offset is not at 0% -- it is unknown -- and a book with no
    Reading Session inside the window has no activity grid.
    """

    reading_session_count: int
    total_reading_seconds: int
    average_reading_session_seconds: int | None
    first_reading_session_start: datetime | None
    last_reading_session_end: datetime | None
    reading_span_days: int | None
    progress_percent: int | None
    activity: ReadingActivity | None


def progress_percent(
    latest_reading_offset: CharacterOffset | None, total_characters: CharacterOffset
) -> int | None:
    """How far through the book's text the reader has got, or ``None`` when unknowable:
    no Latest Reading Offset, or a book of no text.

    Capped at 100: a reader who reached the end has finished the book,
    whatever the arithmetic says.
    """
    if latest_reading_offset is None or total_characters.value == 0:
        return None
    return min(100, round(latest_reading_offset.value / total_characters.value * 100))


class ReadingStatisticsCalculator:
    """Computes a book's reading statistics.

    Every rule the statistics rest on lives here: what "how far through" means,
    how a span of reading is counted, and what is simply unknown. The daily
    grid is the one part it does not decide -- ``ReadingActivityCalculator``
    owns that, and this service asks it, so a caller still assembles the whole
    of ``ReadingStatistics`` in one call.
    """

    def __init__(self, activity_calculator: ReadingActivityCalculator) -> None:
        self.activity_calculator = activity_calculator

    def calculate(
        self,
        contributions: Sequence[ReadingSessionContribution],
        latest_reading_offset: CharacterOffset | None,
        total_characters: CharacterOffset,
        today: date,
        zone: tzinfo,
    ) -> ReadingStatistics:
        """Aggregate what a book's Reading Sessions contribute, as a reader in ``zone`` counts them.

        ``today`` is the reader's own today, which the activity grid's window ends on.
        """
        percent = progress_percent(latest_reading_offset, total_characters)
        activity = self.activity_calculator.calculate(contributions, today, zone)
        if not contributions:
            return ReadingStatistics(
                reading_session_count=0,
                total_reading_seconds=0,
                average_reading_session_seconds=None,
                first_reading_session_start=None,
                last_reading_session_end=None,
                reading_span_days=None,
                progress_percent=percent,
                activity=activity,
            )

        total_reading_seconds = reading_seconds(contributions)
        first_start = min(contribution.start_time for contribution in contributions)
        # The Reading Session that ended last, which overlapping ones can make a
        # different one from the Reading Session that started last.
        last_end = max(contribution.end_time for contribution in contributions)

        return ReadingStatistics(
            reading_session_count=len(contributions),
            total_reading_seconds=total_reading_seconds,
            average_reading_session_seconds=round(total_reading_seconds / len(contributions)),
            first_reading_session_start=first_start,
            last_reading_session_end=last_end,
            reading_span_days=self._reading_span_days(first_start, last_end, zone),
            progress_percent=percent,
            activity=activity,
        )

    def _reading_span_days(self, first_start: datetime, last_end: datetime, zone: tzinfo) -> int:
        """The calendar days the reading spanned, counted inclusively.

        A book read in one Reading Session spans one day, not none: the number answers
        "over how many days", so the day the reader started on counts.
        """
        return (day_in(last_end, zone) - day_in(first_start, zone)).days + 1
