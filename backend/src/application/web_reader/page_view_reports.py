"""The Page Views the Web Reader reports with each reading position."""

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.application.library.locations import Locator
from src.application.reading.services.page_view_placement import ReportedPageView


@dataclass(frozen=True)
class PageViewReport:
    """One screen the Web Reader showed: quotes of its first and last words, and when."""

    start: Locator
    end: Locator
    shown_ms_before_send: int
    duration_ms: int

    def reported_at(self, now: datetime) -> ReportedPageView:
        """The report as the recorder takes it, for a write that arrived at ``now``."""
        try:
            shown_at = now - timedelta(milliseconds=self.shown_ms_before_send)
        except OverflowError:
            # Too far back for a datetime: the earliest one, which every limit rejects.
            shown_at = datetime.min.replace(tzinfo=UTC)
        return ReportedPageView(
            edges=(self.start, self.end), shown_at=shown_at, duration_ms=self.duration_ms
        )
