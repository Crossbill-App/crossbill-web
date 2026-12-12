"""API routes for reading sessions management."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.application.reading.commands.reading_sessions.reading_session_upload_use_case import (
    PageViewUploadData,
    ReadingSessionUploadData,
    ReadingSessionUploadUseCase,
)
from src.application.reading.queries.get_book_reading_sessions_use_case import (
    ReadingSessionQueryUseCase,
)
from src.application.reading.queries.reading_sessions import ReadingSessionView
from src.core import container
from src.domain.identity.entities.user import User
from src.infrastructure.common.client_version import (
    UPGRADE_REQUIRED_RESPONSES,
    require_koreader_plugin,
)
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.epub_unavailable import EPUB_UNAVAILABLE_RESPONSES
from src.infrastructure.common.schemas import PaginatedResponse
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.reading.schemas import (
    Highlight,
    HighlightLabel,
    ReadingSession,
    ReadingSessionSyncRequest,
    ReadingSessionSyncResponse,
    StandardPageRange,
)

router = APIRouter(prefix="", tags=["reading_sessions"])


def _build_session_schema(view: ReadingSessionView) -> ReadingSession:
    """Build the ReadingSession schema from the session-list read model.

    A session's highlights are rendered without their chapter, tags or
    flashcards; this list has never loaded them.
    """
    return ReadingSession(
        id=view.id,
        book_id=view.book_id,
        device_id=view.device_id,
        content_hash=view.content_hash,
        start_time=view.start_time,
        end_time=view.end_time,
        reading_seconds=round(view.reading_time.total_seconds()),
        pages_read=view.pages_read,
        read_ranges=[
            StandardPageRange(first=pages.first, last=pages.last) for pages in view.read_ranges
        ],
        created_at=view.created_at,
        highlights=[
            Highlight(
                id=highlight.id,
                book_id=highlight.book_id,
                chapter_id=highlight.chapter_id,
                text=highlight.text,
                datetime=highlight.datetime,
                created_at=highlight.created_at,
                updated_at=highlight.updated_at,
                label=HighlightLabel(
                    color=highlight.label.color,
                    text=highlight.label.text,
                    display_color=highlight.label.display_color,
                )
                if highlight.label
                else None,
                removed_from_devices=highlight.removed_from_devices,
                chapter=None,
                chapter_number=None,
                tags=[],
                flashcards=[],
            )
            for highlight in view.highlights
        ],
    )


# Gated per route: only the KOReader plugin syncs, the rest serves the web app.
@router.post(
    "/reading_sessions/sync",
    response_model=ReadingSessionSyncResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_koreader_plugin)],
    responses=UPGRADE_REQUIRED_RESPONSES | EPUB_UNAVAILABLE_RESPONSES,
)
async def sync_reading_sessions(
    request: ReadingSessionSyncRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: ReadingSessionUploadUseCase = Depends(
        inject_use_case(container.reading.reading_session_upload_use_case)
    ),
) -> ReadingSessionSyncResponse:
    """
    Sync reading sessions from KOReader for a single book.

    All sessions in a request must be for the same book.

    \f
    Args:
        request: The book's client_book_id and its reading sessions
        use_case: ReadingSessionUploadUseCase injected via dependency container

    Returns:
        ReadingSessionSyncResponse with sync statistics

    Raises:
        BookNotFoundError: If no book matches client_book_id (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    session_data = [
        ReadingSessionUploadData(
            start_time=s.start_time,
            end_time=s.end_time,
            device_id=s.device_id,
            page_views=[
                PageViewUploadData(
                    start_xpoint=p.start_xpoint,
                    end_xpoint=p.end_xpoint,
                    shown_at=p.shown_at,
                    duration_seconds=p.duration_seconds,
                )
                for p in s.page_views
            ],
        )
        for s in request.sessions
    ]

    result = await use_case.upload_reading_sessions(
        client_book_id=request.client_book_id,
        sessions=session_data,
        user_id=current_user.id.value,
    )

    message_parts = []
    if result.created_count > 0:
        message_parts.append(
            f"Created {result.created_count} session{'s' if result.created_count != 1 else ''}"
        )
    if result.skipped_duplicate_count > 0:
        message_parts.append(f"{result.skipped_duplicate_count} skipped (duplicate)")
    if result.refused_count > 0:
        message_parts.append(f"{result.refused_count} refused")

    message = ". ".join(message_parts) + "." if message_parts else "No sessions to process"

    return ReadingSessionSyncResponse(
        message=message,
        book_id=result.book_id.value,
        created_count=result.created_count,
        skipped_duplicate_count=result.skipped_duplicate_count,
        refused_count=result.refused_count,
    )


@router.get(
    "/books/{book_id}/reading_sessions",
    response_model=PaginatedResponse[ReadingSession],
    status_code=status.HTTP_200_OK,
)
async def get_book_reading_sessions(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(30, ge=1, le=1000, description="Maximum sessions to return"),
    offset: int = Query(0, ge=0, description="Number of sessions to skip"),
    use_case: ReadingSessionQueryUseCase = Depends(
        inject_use_case(container.reading.reading_session_query_use_case)
    ),
) -> PaginatedResponse[ReadingSession]:
    """
    Get reading sessions for a specific book.

    Returns reading sessions ordered by start time (newest first).

    \f
    Args:
        book_id: ID of the book
        limit: Maximum number of sessions
        offset: Pagination offset
        use_case: ReadingSessionQueryUseCase injected via dependency container

    Returns:
        PaginatedResponse with sessions list

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    page = await use_case.get_sessions_for_book(
        book_id=book_id,
        user_id=current_user.id.value,
        limit=limit,
        offset=offset,
    )

    return PaginatedResponse[ReadingSession](
        items=[_build_session_schema(view) for view in page.sessions],
        total=page.total,
        offset=offset,
        limit=limit,
    )
