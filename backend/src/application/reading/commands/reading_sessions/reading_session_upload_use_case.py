"""Use case for uploading reading sessions with deduplication and highlight linking."""

from dataclasses import dataclass
from datetime import datetime

import structlog

from src.application.common.transaction import Transaction
from src.application.library.protocols.book_locations_service import BookLocationsServiceProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.services.page_view_placement import ReportedPageView
from src.application.reading.services.reading_session_recorder import (
    ReadingSessionRecorder,
    ReportedSession,
)
from src.domain.common.value_objects import (
    BookId,
    UserId,
    XPointRange,
)
from src.domain.reading.exceptions import BookNotFoundError

logger = structlog.get_logger(__name__)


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
    created_count: int
    skipped_duplicate_count: int
    refused_count: int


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

        Looks up the book by client_book_id, opens its EPUB and hands the sessions to
        the recorder, which places their Page Views, refuses the sessions not worth
        keeping and stores the rest.

        Args:
            client_book_id: Client-provided book identifier
            sessions: List of validated reading sessions for this book
            user_id: ID of the user

        Returns:
            ReadingSessionUploadResult with upload statistics

        Raises:
            BookNotFoundError: If the user has no such book
            UnreadableEpubError: If the stored EPUB's text cannot be read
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

        recorded = await self.recorder.record_sessions(
            book.id,
            user_id_vo,
            book_locations,
            [
                ReportedSession(
                    start_time=session.start_time,
                    end_time=session.end_time,
                    device_id=session.device_id,
                    page_views=[
                        ReportedPageView(
                            edges=XPointRange.parse(item.start_xpoint, item.end_xpoint),
                            shown_at=item.shown_at,
                            duration_ms=item.duration_seconds * 1000,
                        )
                        for item in session.page_views
                    ],
                )
                for session in sessions
            ],
        )
        await self.transaction.commit()

        # Last, so the stamp says the push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        logger.info(
            "reading_session_upload_complete",
            created=recorded.created_count,
            skipped_duplicate=recorded.skipped_duplicate_count,
            refused=recorded.refused_count,
        )

        return ReadingSessionUploadResult(
            book_id=book.id,
            created_count=recorded.created_count,
            skipped_duplicate_count=recorded.skipped_duplicate_count,
            refused_count=recorded.refused_count,
        )
