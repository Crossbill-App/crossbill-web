"""Weighing a pushed session against a browser position when only one says its zone.

Postgres hands back both stored moments with a zone and SQLite hands back neither,
so the API tier can only ever see a matched pair. A KOReader Push that recorded a
zoneless UTC moment beside a browser position that named its zone is the mixed pair
no API test can construct.
"""

from datetime import UTC, datetime, timedelta

from src.application.web_reader.queries.get_resume_position_use_case import (
    GetResumePositionUseCase,
)
from src.application.web_reader.queries.resume_position import (
    BrowserPosition,
    EreaderPosition,
    EreaderStop,
    ResumeCandidates,
)
from src.domain.common.value_objects import XPoint
from src.domain.common.value_objects.ids import BookId, UserId
from src.infrastructure.web_reader.services.crossbill_location_readium_book_locations_service import (
    CrossbillLocationReadiumBookLocationsService,
)
from tests.conftest import MINIMAL_EPUB
from tests.fakes import EpubsByName

NOON = datetime(2026, 5, 1, 12, 0, tzinfo=UTC)


class StoredCandidates:
    """A stand-in for the query adapter, answering with the places it was given."""

    def __init__(self, candidates: ResumeCandidates) -> None:
        self.candidates = candidates

    async def resume_candidates(self, book_id: BookId, user_id: UserId) -> ResumeCandidates:
        return self.candidates


def candidates(ereader_ended_at: datetime, browser_recorded_at: datetime) -> ResumeCandidates:
    return ResumeCandidates(
        ebook_file="book.epub",
        browser=BrowserPosition(
            locator={"href": "resources/OEBPS/chapter2.xhtml", "type": "application/xhtml+xml"},
            recorded_at=browser_recorded_at,
        ),
        ereader=EreaderStop(
            xpoint=XPoint.parse("/body/DocFragment[1]/body/div/p[4]/text().0"),
            ended_at=ereader_ended_at,
        ),
    )


async def answer(ereader_ended_at: datetime, browser_recorded_at: datetime) -> type:
    use_case = GetResumePositionUseCase(
        StoredCandidates(candidates(ereader_ended_at, browser_recorded_at)),
        EpubsByName({"book.epub": MINIMAL_EPUB}),
        CrossbillLocationReadiumBookLocationsService(),
    )
    resume = await use_case.get_resume_position(BookId(1), UserId(1))
    return type(resume)


async def test_a_zoneless_reading_session_a_minute_later_still_beats_the_browser() -> None:
    later = (NOON + timedelta(minutes=1)).replace(tzinfo=None)

    assert await answer(ereader_ended_at=later, browser_recorded_at=NOON) == EreaderPosition


async def test_a_zoneless_reading_session_a_minute_earlier_still_loses_to_the_browser() -> None:
    earlier = (NOON - timedelta(minutes=1)).replace(tzinfo=None)

    assert await answer(ereader_ended_at=earlier, browser_recorded_at=NOON) == BrowserPosition
