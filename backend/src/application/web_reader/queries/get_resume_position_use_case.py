"""Read use case behind the reading-position read: where does this book open?"""

import asyncio
from datetime import UTC

import structlog

from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocationsServiceProtocol,
)
from src.application.web_reader.queries.resume_position import (
    ResumePosition,
    ResumePositionQueryProtocol,
    ResumeSource,
)
from src.domain.common.devices import WEB_READER_DEVICE_ID
from src.domain.common.time import as_aware
from src.domain.common.value_objects.ids import BookId, UserId
from src.domain.reading.exceptions import BookNotFoundError

logger = structlog.get_logger(__name__)


class GetResumePositionUseCase:
    """Answer where the Web Reader should open a book: the latest Stop from any device."""

    def __init__(
        self,
        resume_position_query: ResumePositionQueryProtocol,
        file_repository: FileRepositoryProtocol,
        book_locations_service: ReadiumBookLocationsServiceProtocol,
    ) -> None:
        self.resume_position_query = resume_position_query
        self.file_repository = file_repository
        self.book_locations_service = book_locations_service

    async def get_resume_position(self, book_id: BookId, user_id: UserId) -> ResumePosition | None:
        """Return where to open this book, or ``None`` if there is nowhere to resume to.

        A Stop the book no longer places is logged and answered as ``None``.

        Raises:
            BookNotFoundError: If the user has no such book.
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read.
        """
        book = await self.resume_position_query.resumable_book(book_id, user_id)
        if book is None:
            raise BookNotFoundError(book_id.value)
        stop = book.latest_stop
        if stop is None:
            return None
        book_locations = await read_stored_epub(
            book, self.file_repository, self.book_locations_service
        )
        locator = await asyncio.to_thread(book_locations.caret_locator_of, stop.xpoint)
        if locator is None:
            logger.error(
                "resume_stop_not_placed", book_id=book_id.value, xpoint=stop.xpoint.to_string()
            )
            return None
        return ResumePosition(
            locator=locator,
            source=ResumeSource.WEB
            if stop.device_id == WEB_READER_DEVICE_ID
            else ResumeSource.EREADER,
            recorded_at=as_aware(stop.ended_at).astimezone(UTC),
        )
