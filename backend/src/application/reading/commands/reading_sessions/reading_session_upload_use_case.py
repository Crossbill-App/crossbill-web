"""Use case for uploading reading sessions with deduplication and highlight linking."""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timedelta

import structlog

from src.application.library.commands.book_files.backfill_end_position import (
    backfill_end_position,
)
from src.application.library.protocols.book_offsets_service import (
    BookOffsets,
    BookOffsetsServiceProtocol,
)
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.protocols.position_index_service import PositionIndexServiceProtocol
from src.application.reading.page_view_placement import place_page_view
from src.application.reading.protocols.highlight_repository import (
    HighlightRepositoryProtocol,
)
from src.application.reading.protocols.reading_session_repository import (
    ReadingSessionRepositoryProtocol,
)
from src.application.web_reader.protocols.position_anchor_service import (
    PositionAnchorServiceProtocol,
)
from src.application.web_reader.publications import epub_content_hash
from src.application.web_reader.session_endpoints import endpoint_xpoints, paired_by_session
from src.config import get_settings
from src.domain.common.exceptions import DomainError, XPointParseError
from src.domain.common.value_objects import (
    BookId,
    ReadingSessionId,
    UserId,
    XPoint,
    XPointRange,
)
from src.domain.common.value_objects.position import Position
from src.domain.common.value_objects.position_index import PositionIndex
from src.domain.reading.entities.highlight import Highlight
from src.domain.reading.entities.reading_session import ReadingSession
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
    start_xpoint: str | None = None
    end_xpoint: str | None = None
    start_page: int | None = None
    end_page: int | None = None
    device_id: str | None = None
    page_views: list[PageViewUploadData] = field(default_factory=list)


@dataclass
class ReadingSessionUploadResult:
    """Result of upload operation."""

    book_id: BookId
    created_count: int
    skipped_duplicate_count: int
    linked_highlights_count: int


class ReadingSessionUploadUseCase:
    """Use case for uploading and processing reading sessions."""

    def __init__(
        self,
        session_repository: ReadingSessionRepositoryProtocol,
        book_repository: BookRepositoryProtocol,
        highlight_repository: HighlightRepositoryProtocol,
        position_index_service: PositionIndexServiceProtocol,
        book_offsets_service: BookOffsetsServiceProtocol,
        position_anchor_service: PositionAnchorServiceProtocol,
        file_repository: FileRepositoryProtocol,
    ) -> None:
        self.session_repository = session_repository
        self.book_repository = book_repository
        self.highlight_repository = highlight_repository
        self.position_index_service = position_index_service
        self.book_offsets_service = book_offsets_service
        self._position_anchor_service = position_anchor_service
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
        1. Looks up the book by client_book_id
        2. Creates ReadingSession entities, hashed by book_id + user_id + start_time + device_id
        3. Keeps those worth keeping (minimum duration, moved somewhere), recording
           the Page Views that resolve
        4. Bulk creates the new sessions and their Page Views in one transaction
        5. Links highlights to created sessions
        6. Derives and stores a Readium Locator for both endpoints of each session

        Args:
            client_book_id: Client-provided book identifier
            sessions: List of validated reading sessions for this book
            user_id: ID of the user

        Returns:
            ReadingSessionUploadResult with upload statistics
        """
        logger.info(
            "processing_reading_session_upload",
            session_count=len(sessions),
            client_book_id=client_book_id,
        )

        # Get book by client_book_id
        user_id_vo = UserId(user_id)
        book = await self.book_repository.find_by_client_book_id(client_book_id, user_id_vo)

        if not book:
            logger.error(
                "book_not_found_for_reading_session_upload",
                client_book_id=client_book_id,
            )
            raise BookNotFoundError(client_book_id)

        # The bytes outlive the index: the locators below are derived from them too
        epub_content = None
        position_index = None
        book_offsets = None
        if book.file_type == "epub" and book.ebook_file:
            epub_content = await self.file_repository.get_epub(book.ebook_file)
            if epub_content:
                position_index = self.position_index_service.build_position_index(epub_content)
                book_offsets = await asyncio.to_thread(self.book_offsets_service.open, epub_content)

        if position_index is not None:
            await backfill_end_position(book, position_index, self.book_repository)

        domain_sessions: list[ReadingSession] = []
        for session in sessions:
            domain_session = self._session_worth_keeping(
                session, user_id_vo, book.id, position_index
            )
            if domain_session is None:
                continue
            if session.page_views:
                if book_offsets is None:
                    logger.warning(
                        "dropping_page_views_without_epub",
                        count=len(session.page_views),
                        session_start=session.start_time,
                    )
                else:
                    self._record_page_views(domain_session, session.page_views, book_offsets)
            domain_sessions.append(domain_session)

        logger.debug(
            "calling_bulk_create",
            sessions_to_save=len(domain_sessions),
        )

        result = await self.session_repository.bulk_create(user_id_vo, domain_sessions)
        created_count = result.created_count
        skipped_duplicate_count = len(domain_sessions) - created_count

        logger.debug(
            "bulk_create_result",
            created_count=created_count,
            skipped_duplicate_count=skipped_duplicate_count,
        )

        # Link highlights to created reading sessions
        linked_count = 0
        if result.created_sessions:
            linked_count = await self._link_highlights_to_sessions(
                book.id, user_id_vo, result.created_sessions
            )
            logger.info(
                "linked_highlights_to_sessions",
                linked_count=linked_count,
                session_count=len(result.created_sessions),
            )

        # One parse for the whole sync, covering both endpoints of every session
        await self._store_locators(epub_content, result.created_sessions, book.id)

        # Last, so the stamp says the push landed rather than that it was attempted
        book.mark_as_synced()
        await self.book_repository.save(book)

        logger.info(
            "reading_session_upload_complete",
            created=created_count,
            skipped_duplicate=skipped_duplicate_count,
            linked_highlights=linked_count,
        )

        return ReadingSessionUploadResult(
            book_id=book.id,
            created_count=created_count,
            skipped_duplicate_count=skipped_duplicate_count,
            linked_highlights_count=linked_count,
        )

    def _session_worth_keeping(
        self,
        session: ReadingSessionUploadData,
        user_id: UserId,
        book_id: BookId,
        position_index: PositionIndex | None,
    ) -> ReadingSession | None:
        """The uploaded session as an entity, or ``None`` if it is invalid or not worth keeping."""
        start_position, end_position = self._resolve_positions(session, position_index)
        xpoint_range = None
        if session.start_xpoint and session.end_xpoint:
            try:
                xpoint_range = XPointRange.parse(session.start_xpoint, session.end_xpoint)
            except ValueError:
                logger.warning(
                    "skipping_invalid_xpoint_range",
                    start_xpoint=session.start_xpoint,
                    end_xpoint=session.end_xpoint,
                )

        try:
            domain_session = ReadingSession(
                id=ReadingSessionId.generate(),
                user_id=user_id,
                book_id=book_id,
                start_time=session.start_time,
                end_time=session.end_time,
                start_xpoint=xpoint_range,
                start_page=session.start_page,
                end_page=session.end_page,
                start_position=start_position,
                end_position=end_position,
                device_id=session.device_id,
            )
        except DomainError:
            logger.warning(
                "skipping_invalid_session",
                start_time=session.start_time,
                end_time=session.end_time,
                start_page=session.start_page,
                end_page=session.end_page,
            )
            return None
        if not domain_session.is_worth_keeping(self.minimum_duration):
            logger.debug("skipping_session_not_worth_keeping", start_time=session.start_time)
            return None
        return domain_session

    def _resolve_positions(
        self,
        session: ReadingSessionUploadData,
        position_index: PositionIndex | None,
    ) -> tuple[Position | None, Position | None]:
        """Resolve start/end positions for a session from its xpoints."""
        if position_index and session.start_xpoint and session.end_xpoint:
            return (
                position_index.resolve(session.start_xpoint),
                position_index.resolve(session.end_xpoint),
            )
        return (None, None)

    def _record_page_views(
        self,
        session: ReadingSession,
        uploaded: list[PageViewUploadData],
        book_offsets: BookOffsets,
    ) -> None:
        """Record the uploaded Page Views on their session, dropping the ones that cannot be placed.

        Contained like the locators: a Page View is never worth failing a sync over.
        """
        page_views: list[PageView] = []
        for item in uploaded:
            page_view = self._place_page_view(item, book_offsets)
            if page_view is None:
                logger.warning(
                    "dropping_invalid_page_view",
                    session_start=session.start_time,
                    start_xpoint=item.start_xpoint,
                    end_xpoint=item.end_xpoint,
                )
            else:
                page_views.append(page_view)
        session.record_page_views(page_views)

    def _place_page_view(
        self, item: PageViewUploadData, book_offsets: BookOffsets
    ) -> PageView | None:
        try:
            start_xpoint, end_xpoint = (
                XPoint.parse(item.start_xpoint),
                XPoint.parse(item.end_xpoint),
            )
        except XPointParseError:
            return None
        return place_page_view(
            book_offsets,
            start_xpoint,
            end_xpoint,
            shown_at=item.shown_at,
            duration_ms=item.duration_seconds * 1000,
        )

    async def _store_locators(
        self,
        epub_content: bytes | None,
        sessions: list[ReadingSession],
        book_id: BookId,
    ) -> None:
        """Derive a caret Locator for both endpoints of every placed session and store them.

        Contained on purpose: ``/reading_sessions/sync`` is plugin-only surface,
        so a locator that will not derive is a null column, never a failed sync.
        """
        if not epub_content:
            return

        points = endpoint_xpoints(sessions)
        if not points:
            return

        try:
            locators = await self._position_anchor_service.locators_for_xpoints(
                epub_content, points
            )
            await self.session_repository.bulk_update_locators(
                paired_by_session(points, locators), epub_content_hash(epub_content)
            )
        except Exception:
            logger.exception(
                "reading_session_locator_derivation_failed",
                book_id=book_id.value,
                count=len(points) // 2,
            )

    async def _link_highlights_to_sessions(
        self,
        book_id: BookId,
        user_id: UserId,
        sessions: list[ReadingSession],
    ) -> int:
        """
        Link highlights to reading sessions based on position overlap.

        For each session, finds highlights whose position falls within the session's
        xpoint-based reading range.

        Args:
            book_id: ID of the book
            user_id: ID of the user
            sessions: List of newly created reading sessions

        Returns:
            Total number of highlight-session links created
        """
        # Get all highlights for this book via repository
        highlights = await self.highlight_repository.find_by_book_id(book_id, user_id)

        if not highlights:
            return 0

        # Build list of (session_id, highlight_id) pairs to link
        session_highlight_pairs = []

        for session in sessions:
            matching_highlights = self._find_matching_highlights(session, highlights)

            if matching_highlights:
                for highlight in matching_highlights:
                    session_highlight_pairs.append((session.id, highlight.id))

        # Bulk insert links via repository
        if session_highlight_pairs:
            return await self.session_repository.link_highlights_to_sessions(
                session_highlight_pairs
            )

        return 0

    def _find_matching_highlights(
        self,
        session: ReadingSession,
        highlights: list[Highlight],
    ) -> list[Highlight]:
        """
        Find highlights that fall within a reading session's range.

        Uses position-based matching: highlight.position BETWEEN session positions.
        Sessions without resolved positions return no matches.

        Args:
            session: The reading session to match against
            highlights: List of candidate highlights

        Returns:
            List of highlights that fall within the session's range
        """
        if session.start_position is None or session.end_position is None:
            return []

        matching = []
        for highlight in highlights:
            try:
                if (
                    highlight.position is not None
                    and session.start_position <= highlight.position <= session.end_position
                ):
                    matching.append(highlight)
            except Exception as e:
                logger.warning(
                    "highlight_matching_error",
                    highlight_id=highlight.id.value,
                    session_id=session.id.value,
                    error=str(e),
                )
                continue

        return matching
