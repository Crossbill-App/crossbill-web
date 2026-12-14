"""Read use case behind the reading-position read: where does this book open?"""

import asyncio
from dataclasses import replace

import structlog

from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocationsServiceProtocol,
)
from src.application.web_reader.queries.resume_position import (
    BrowserPosition,
    EreaderPosition,
    EreaderStop,
    ResumeCandidates,
    ResumePositionQueryProtocol,
)
from src.domain.common.time import as_aware
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.exceptions import BookNotFoundError

logger = structlog.get_logger(__name__)


class GetResumePositionUseCase:
    """Answer where the web reader should open a book, across every device."""

    def __init__(
        self,
        resume_position_query: ResumePositionQueryProtocol,
        file_repository: FileRepositoryProtocol,
        book_locations_service: ReadiumBookLocationsServiceProtocol,
    ) -> None:
        self.resume_position_query = resume_position_query
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service

    async def get_resume_position(
        self, book_id: BookId, user_id: UserId
    ) -> BrowserPosition | EreaderPosition | None:
        """Return where to open this book, or ``None`` if it has been read nowhere.

        An e-reader's stop the book no longer places is logged and passed over for the
        Web Reader's position: it is the latest place still known.

        Raises:
            BookNotFoundError: If the user has no such book.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        candidates = await self.resume_position_query.resume_candidates(book_id, user_id)
        if candidates is None:
            raise BookNotFoundError(book_id.value)
        browser, ereader = candidates.browser, candidates.ereader
        # Both moments are a reader's own clock saying when they were at a place,
        # which is the only comparison available: an e-reader's Reading Session arrives
        # here whenever the e-reader next syncs. A tie goes to the Web Reader, whose locator
        # is what a navigator itself produced.
        if ereader is not None and (
            browser is None or as_aware(ereader.ended_at) > as_aware(browser.recorded_at)
        ):
            position = await self._ereader_position(candidates, ereader, book_id)
            if position is not None:
                return position
        if browser is None:
            return None
        return replace(browser, recorded_at=as_aware(browser.recorded_at))

    async def _ereader_position(
        self, candidates: ResumeCandidates, ereader: EreaderStop, book_id: BookId
    ) -> EreaderPosition | None:
        book_locations = await read_stored_epub(
            candidates, self.file_repository, self.book_locations_service
        )
        locator = await asyncio.to_thread(book_locations.caret_locator_of, ereader.xpoint)
        if locator is None:
            logger.error(
                "resume_stop_not_placed", book_id=book_id.value, xpoint=ereader.xpoint.to_string()
            )
            return None
        return EreaderPosition(locator=locator, ended_at=as_aware(ereader.ended_at))
