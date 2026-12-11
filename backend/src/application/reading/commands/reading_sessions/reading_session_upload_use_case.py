"""Use case for uploading reading sessions with deduplication and highlight linking."""

import asyncio
from dataclasses import dataclass
from datetime import datetime, timedelta

import structlog

from src.application.library.locations import Locator
from src.application.library.protocols.book_locations_service import (
    BookLocations,
    BookLocationsServiceProtocol,
)
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.stored_epub import read_stored_epub
from src.application.reading.placement import stopping_place
from src.application.reading.protocols.reading_session_repository import (
    ReadingSessionRepositoryProtocol,
)
from src.application.reading.services.page_view_placement import (
    XPointPageView,
    place_reported_page_views,
)
from src.config import get_settings
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects import (
    BookId,
    UserId,
    XPointRange,
)
from src.domain.reading.entities.reading_session import ReadingSession, Refusal
from src.domain.reading.exceptions import BookNotFoundError
from src.domain.reading.value_objects.page_view import PageView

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
        session_repository: ReadingSessionRepositoryProtocol,
        book_repository: BookRepositoryProtocol,
        book_locations_service: BookLocationsServiceProtocol,
        file_repository: FileRepositoryProtocol,
    ) -> None:
        self.session_repository = session_repository
        self.book_repository = book_repository
        self.book_locations_service = book_locations_service
        self.file_repository = file_repository

        settings = get_settings()
        self.minimum_reading_time = timedelta(seconds=settings.MINIMUM_READING_SESSION_DURATION)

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
        2. Places each session's Page Views, dropping those the book cannot place
        3. Refuses the sessions not worth keeping, and gives the rest where the reader
           stopped: the start of the Page View shown last
        4. Bulk creates the new sessions, with the Locator of where each stopped, and
           their Page Views in one transaction, which links each to the highlights on
           its Page Views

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

        placed = [
            (item, await self._placed_page_views(item, book.id, book_locations))
            for item in sessions
        ]
        kept = await asyncio.to_thread(
            self._kept_sessions, placed, user_id_vo, book.id, book_locations
        )
        result = await self.session_repository.bulk_create(user_id_vo, kept)
        created_count = result.created_count
        skipped_duplicate_count = len(kept) - created_count
        refused_count = len(sessions) - len(kept)

        # Last, so the stamp says the push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        logger.info(
            "reading_session_upload_complete",
            created=created_count,
            skipped_duplicate=skipped_duplicate_count,
            refused=refused_count,
        )

        return ReadingSessionUploadResult(
            book_id=book.id,
            created_count=created_count,
            skipped_duplicate_count=skipped_duplicate_count,
            refused_count=refused_count,
        )

    def _kept_sessions(
        self,
        placed: list[tuple[ReadingSessionUploadData, list[PageView]]],
        user_id: UserId,
        book_id: BookId,
        book_locations: BookLocations,
    ) -> list[tuple[ReadingSession, Locator]]:
        """The sessions to store, each with the Locator of where it stopped."""
        sessions = (
            self._kept(item, page_views, user_id, book_id, book_locations)
            for item, page_views in placed
        )
        return [kept for kept in sessions if kept is not None]

    def _kept(
        self,
        uploaded: ReadingSessionUploadData,
        page_views: list[PageView],
        user_id: UserId,
        book_id: BookId,
        book_locations: BookLocations,
    ) -> tuple[ReadingSession, Locator] | None:
        """The uploaded session to store, or ``None`` when it is refused."""
        stop = stopping_place(book_locations, page_views)
        if stop is None:
            self._log_refused(uploaded, Refusal.NO_PAGE_VIEW)
            return None
        try:
            session = ReadingSession.create(
                user_id=user_id,
                book_id=book_id,
                start_time=uploaded.start_time,
                end_time=uploaded.end_time,
                stopped_at=stop.place,
                device_id=uploaded.device_id,
            )
        except DomainError:
            self._log_refused(uploaded, Refusal.END_BEFORE_START)
            return None
        session.record_page_views(page_views)
        if (refusal := session.refusal(self.minimum_reading_time)) is not None:
            self._log_refused(uploaded, refusal)
            return None
        return session, stop.locator

    async def _placed_page_views(
        self, uploaded: ReadingSessionUploadData, book_id: BookId, book_locations: BookLocations
    ) -> list[PageView]:
        return await place_reported_page_views(
            book_locations,
            book_id,
            [
                XPointPageView(
                    xpoints=XPointRange.parse(item.start_xpoint, item.end_xpoint),
                    shown_at=item.shown_at,
                    duration_ms=item.duration_seconds * 1000,
                )
                for item in uploaded.page_views
            ],
        )

    def _log_refused(self, uploaded: ReadingSessionUploadData, reason: Refusal) -> None:
        logger.info(
            "refusing_reading_session",
            reason=reason,
            start_time=uploaded.start_time,
            end_time=uploaded.end_time,
            device_id=uploaded.device_id,
        )
