"""Use case for a Push of one book's Reading Sessions from an e-reader."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from functools import partial

import structlog

from src.application.common.transaction import Transaction
from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.services.page_view_placement import (
    place_between,
    place_received_page_views,
)
from src.application.reading.services.reading_session_recorder import (
    PlacedReadingSession,
    ReadingSessionRecorder,
)
from src.domain.common.value_objects import (
    BookId,
    Placement,
    UserId,
    XPointRange,
)
from src.domain.reading.exceptions import BookNotFoundError
from src.domain.reading.value_objects.page_view import PageViewRefusal

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class XPointPageView:
    """A Page View KOReader pushes: the xpoints of its first and last characters."""

    xpoints: XPointRange
    shown_at: datetime
    duration_ms: int


@dataclass(frozen=True)
class PushedReadingSession:
    """A Reading Session KOReader pushes, its Page Views parsed but not yet placed."""

    start_time: datetime
    end_time: datetime
    page_views: Sequence[XPointPageView]
    device_id: str


@dataclass
class ReadingSessionPushResult:
    """What one Push created, its Duplicates and what it refused."""

    book_id: BookId
    created: int
    duplicates: int
    refused: int


class ReadingSessionPushUseCase:
    """Use case for a Push of one book's Reading Sessions."""

    def __init__(
        self,
        recorder: ReadingSessionRecorder,
        transaction: Transaction,
        book_repository: BookRepositoryProtocol,
        book_locations_service: BookLocationsServiceProtocol,
        file_repository: FileRepositoryProtocol,
    ) -> None:
        self.recorder = recorder
        self.transaction = transaction
        self.book_repository = book_repository
        self.book_locations_service = book_locations_service
        self.file_repository = file_repository

    async def push_reading_sessions(
        self,
        ereader_book_id: str,
        reading_sessions: list[PushedReadingSession],
        user_id: int,
    ) -> ReadingSessionPushResult:
        """
        Store a Push of one book's Reading Sessions from KOReader.

        This method:
        1. Looks up the book by its E-reader Book ID and opens its EPUB
        2. Places each Reading Session's Page Views, refusing those the book cannot place
        3. Records the Reading Sessions, which refuses those not worth keeping, and commits
        4. Marks the book synced

        Args:
            ereader_book_id: The book's E-reader Book ID
            reading_sessions: The validated Reading Sessions of this book
            user_id: ID of the user

        Returns:
            ReadingSessionPushResult with the Push's counts

        Raises:
            BookNotFoundError: If the user has no such book
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read
        """
        logger.info(
            "processing_reading_session_push",
            reading_session_count=len(reading_sessions),
            ereader_book_id=ereader_book_id,
        )

        user_id_vo = UserId(user_id)
        book = await self.book_repository.find_by_ereader_book_id(ereader_book_id, user_id_vo)

        if not book:
            logger.error(
                "book_not_found_for_reading_session_push",
                ereader_book_id=ereader_book_id,
            )
            raise BookNotFoundError(ereader_book_id)

        book_locations = await read_stored_epub(
            book, self.file_repository, self.book_locations_service
        )

        place = partial(_place_xpoint_page_view, book_locations)
        placed = [
            PlacedReadingSession(
                start_time=item.start_time,
                end_time=item.end_time,
                device_id=item.device_id,
                page_views=await place_received_page_views(book.id, item.page_views, place),
            )
            for item in reading_sessions
        ]
        recorded = await self.recorder.record(book.id, user_id_vo, placed)
        await self.transaction.commit()

        # Last, so the stamp says the Push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        logger.info(
            "reading_session_push_complete",
            created=recorded.created,
            duplicates=recorded.duplicates,
            refused=recorded.refused,
        )

        return ReadingSessionPushResult(
            book_id=book.id,
            created=recorded.created,
            duplicates=recorded.duplicates,
            refused=recorded.refused,
        )


def _place_xpoint_page_view(
    book_locations: BookLocations, page_view: XPointPageView
) -> Placement | PageViewRefusal:
    start = book_locations.offset_of(page_view.xpoints.start)
    end = book_locations.offset_of(page_view.xpoints.end)
    if start is None or end is None:
        return PageViewRefusal.NOT_IN_BOOK
    return place_between(page_view.xpoints, start, end)
