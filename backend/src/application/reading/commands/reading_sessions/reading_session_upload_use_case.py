"""Use case for uploading reading sessions with deduplication and highlight linking."""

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
    PageViewPlace,
    PageViewRefusal,
    place_reported_page_views,
)
from src.application.reading.services.reading_session_recorder import (
    PlacedSession,
    ReadingSessionRecorder,
)
from src.domain.common.value_objects import (
    BookId,
    UserId,
    XPointRange,
)
from src.domain.reading.exceptions import BookNotFoundError
from src.domain.reading.value_objects.page_view import PageView

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class XPointPageView:
    """A screen KOReader reports: the xpoints of its first and last characters."""

    xpoints: XPointRange
    shown_at: datetime
    duration_ms: int


@dataclass
class PageViewUploadData:
    """DTO for one Page View of an uploaded session."""

    start_xpoint: str
    end_xpoint: str
    shown_at: datetime
    duration_seconds: int


@dataclass
class ReadingSessionUploadData:
    """DTO for session upload from API."""

    start_time: datetime
    end_time: datetime
    page_views: list[PageViewUploadData]
    device_id: str


@dataclass
class ReadingSessionUploadResult:
    """Result of upload operation."""

    book_id: BookId
    created: int
    duplicates: int
    refused: int


class ReadingSessionUploadUseCase:
    """Use case for uploading and processing reading sessions."""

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

    async def upload_reading_sessions(
        self,
        client_book_id: str,
        sessions: list[ReadingSessionUploadData],
        user_id: int,
    ) -> ReadingSessionUploadResult:
        """
        Process reading session upload from KOReader for a single book.

        This method:
        1. Looks up the book by client_book_id and opens its EPUB
        2. Places each session's Page Views, refusing those the book cannot place
        3. Records the sessions, which refuses those not worth keeping, and commits
        4. Marks the book synced

        Args:
            client_book_id: Client-provided book identifier
            sessions: List of validated reading sessions for this book
            user_id: ID of the user

        Returns:
            ReadingSessionUploadResult with upload statistics

        Raises:
            BookNotFoundError: If the user has no such book
            EpubUnavailableError: If the book's stored EPUB is missing or cannot be read
        """
        logger.info(
            "processing_reading_session_upload",
            session_count=len(sessions),
            client_book_id=client_book_id,
        )

        user_id_vo = UserId(user_id)
        book = await self.book_repository.find_by_client_book_id(client_book_id, user_id_vo)

        if not book:
            logger.error(
                "book_not_found_for_reading_session_upload",
                client_book_id=client_book_id,
            )
            raise BookNotFoundError(client_book_id)

        book_locations = await read_stored_epub(
            book, self.file_repository, self.book_locations_service
        )

        placed = [
            PlacedSession(
                start_time=item.start_time,
                end_time=item.end_time,
                device_id=item.device_id,
                page_views=await self._placed_page_views(item, book.id, book_locations),
            )
            for item in sessions
        ]
        recorded = await self.recorder.record_sessions(book.id, user_id_vo, placed)
        await self.transaction.commit()

        # Last, so the stamp says the push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        logger.info(
            "reading_session_upload_complete",
            created=recorded.created,
            duplicates=recorded.duplicates,
            refused=recorded.refused,
        )

        return ReadingSessionUploadResult(
            book_id=book.id,
            created=recorded.created,
            duplicates=recorded.duplicates,
            refused=recorded.refused,
        )

    async def _placed_page_views(
        self, uploaded: ReadingSessionUploadData, book_id: BookId, book_locations: BookLocations
    ) -> list[PageView]:
        return await place_reported_page_views(
            book_id,
            [
                XPointPageView(
                    xpoints=XPointRange.parse(item.start_xpoint, item.end_xpoint),
                    shown_at=item.shown_at,
                    duration_ms=item.duration_seconds * 1000,
                )
                for item in uploaded.page_views
            ],
            partial(_place_xpoint_page_view, book_locations),
        )


def _place_xpoint_page_view(
    book_locations: BookLocations, report: XPointPageView
) -> PageViewPlace | PageViewRefusal:
    offsets = book_locations.range_of(report.xpoints)
    if offsets is not None:
        return PageViewPlace(report.xpoints, offsets)
    start = book_locations.offset_of(report.xpoints.start)
    end = book_locations.offset_of(report.xpoints.end)
    if start is not None and end is not None and end < start:
        return PageViewRefusal.END_BEFORE_START
    return PageViewRefusal.NOT_IN_BOOK
