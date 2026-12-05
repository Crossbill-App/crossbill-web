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
from src.application.reading.placement import place_page_view, stopping_place
from src.application.reading.protocols.highlight_repository import (
    HighlightRepositoryProtocol,
)
from src.application.reading.protocols.reading_session_repository import (
    ReadingSessionRepositoryProtocol,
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
from src.domain.reading.value_objects.session_offsets import SessionOffsets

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
    device_id: str | None = None


@dataclass
class ReadingSessionUploadResult:
    """Result of upload operation."""

    book_id: BookId
    created_count: int
    skipped_duplicate_count: int
    refused_count: int
    linked_highlights_count: int


def _linking_span(session: ReadingSession) -> SessionOffsets | None:
    """From where the session's first Page View starts to where it stopped."""
    if session.stopped_at is None or not session.new_page_views:
        return None
    first = min(session.new_page_views, key=lambda page_view: page_view.shown_at)
    return SessionOffsets(first.offsets.start, session.stopped_at.offset)


class ReadingSessionUploadUseCase:
    """Use case for uploading and processing reading sessions."""

    def __init__(
        self,
        session_repository: ReadingSessionRepositoryProtocol,
        book_repository: BookRepositoryProtocol,
        highlight_repository: HighlightRepositoryProtocol,
        book_locations_service: BookLocationsServiceProtocol,
        file_repository: FileRepositoryProtocol,
    ) -> None:
        self.session_repository = session_repository
        self.book_repository = book_repository
        self.highlight_repository = highlight_repository
        self.book_locations_service = book_locations_service
        self.file_repository = file_repository

        settings = get_settings()
        self.minimum_duration = timedelta(seconds=settings.MINIMUM_READING_SESSION_DURATION)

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
           their Page Views in one transaction
        5. Links highlights to created sessions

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

        kept = await asyncio.to_thread(
            self._kept_sessions, sessions, user_id_vo, book.id, book_locations
        )
        result = await self.session_repository.bulk_create(user_id_vo, kept)
        created_count = result.created_count
        skipped_duplicate_count = len(kept) - created_count
        refused_count = len(sessions) - len(kept)

        linked_count = await self._link_highlights_to_sessions(
            book.id, user_id_vo, result.created_sessions
        )

        # Last, so the stamp says the push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        logger.info(
            "reading_session_upload_complete",
            created=created_count,
            skipped_duplicate=skipped_duplicate_count,
            refused=refused_count,
            linked_highlights=linked_count,
        )

        return ReadingSessionUploadResult(
            book_id=book.id,
            created_count=created_count,
            skipped_duplicate_count=skipped_duplicate_count,
            refused_count=refused_count,
            linked_highlights_count=linked_count,
        )

    def _kept_sessions(
        self,
        uploaded: list[ReadingSessionUploadData],
        user_id: UserId,
        book_id: BookId,
        book_locations: BookLocations,
    ) -> list[tuple[ReadingSession, Locator | None]]:
        """The sessions to store, each with the Locator of where it stopped."""
        placed = (self._kept(item, user_id, book_id, book_locations) for item in uploaded)
        return [kept for kept in placed if kept is not None]

    def _kept(
        self,
        uploaded: ReadingSessionUploadData,
        user_id: UserId,
        book_id: BookId,
        book_locations: BookLocations,
    ) -> tuple[ReadingSession, Locator | None] | None:
        """The uploaded session to store, or ``None`` when it is refused."""
        page_views = self._placed_page_views(uploaded, book_locations)
        stop = stopping_place(book_locations, page_views)
        try:
            session = ReadingSession.create(
                user_id=user_id,
                book_id=book_id,
                start_time=uploaded.start_time,
                end_time=uploaded.end_time,
                stopped_at=stop.place if stop else None,
                device_id=uploaded.device_id,
            )
        except DomainError:
            self._log_refused(uploaded, Refusal.END_BEFORE_START)
            return None
        session.record_page_views(page_views)
        refusal = session.refusal(self.minimum_duration, has_stored_page_views=False)
        if refusal is not None:
            self._log_refused(uploaded, refusal)
            return None
        return session, stop.locator if stop else None

    def _placed_page_views(
        self, uploaded: ReadingSessionUploadData, book_locations: BookLocations
    ) -> list[PageView]:
        """The uploaded Page Views the book places; each of the others is logged and dropped."""
        placed: list[PageView] = []
        for item in uploaded.page_views:
            page_view = place_page_view(
                book_locations,
                XPointRange.parse(item.start_xpoint, item.end_xpoint),
                shown_at=item.shown_at,
                duration_ms=item.duration_seconds * 1000,
            )
            if page_view is None:
                logger.warning(
                    "dropping_invalid_page_view",
                    session_start=uploaded.start_time,
                    start_xpoint=item.start_xpoint,
                    end_xpoint=item.end_xpoint,
                )
            else:
                placed.append(page_view)
        return placed

    def _log_refused(self, uploaded: ReadingSessionUploadData, reason: Refusal) -> None:
        logger.info(
            "refusing_reading_session",
            reason=reason,
            start_time=uploaded.start_time,
            end_time=uploaded.end_time,
            device_id=uploaded.device_id,
        )

    async def _link_highlights_to_sessions(
        self,
        book_id: BookId,
        user_id: UserId,
        sessions: list[ReadingSession],
    ) -> int:
        """Link each new session to the book's highlights its span contains, returning the
        link count."""
        if not sessions:
            return 0
        highlights = await self.highlight_repository.find_by_book_id(book_id, user_id)
        spans = {session.id: _linking_span(session) for session in sessions}
        pairs = [
            (session_id, highlight.id)
            for session_id, span in spans.items()
            if span is not None
            for highlight in highlights
            if span.contains(highlight.offsets.start)
        ]
        if not pairs:
            return 0
        return await self.session_repository.link_highlights_to_sessions(pairs)
