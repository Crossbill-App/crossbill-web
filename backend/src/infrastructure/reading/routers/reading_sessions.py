"""API routes for Reading Sessions."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.application.reading.commands.reading_sessions.reading_session_push_use_case import (
    PushedReadingSession,
    ReadingSessionPushUseCase,
    XPointPageView,
)
from src.application.reading.queries.get_book_reading_sessions_use_case import (
    ReadingSessionQueryUseCase,
)
from src.application.reading.queries.reading_sessions import ReadingSessionView
from src.domain.common.value_objects import XPointRange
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
    ReadingSessionPushRequest,
    ReadingSessionPushResponse,
    StandardPageRange,
)

router = APIRouter(prefix="", tags=["reading_sessions"])


def _build_reading_session_schema(view: ReadingSessionView) -> ReadingSession:
    """Build the ReadingSession schema from the Reading Session list read model.

    A Reading Session's highlights are rendered without their chapter, tags or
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
        standard_page_ranges=[
            StandardPageRange(first=pages.first, last=pages.last)
            for pages in view.standard_page_ranges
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
                    color_code=highlight.label.color_code,
                )
                if highlight.label
                else None,
                withheld=highlight.withheld,
                starred=highlight.starred,
                chapter=None,
                chapter_number=None,
                tags=[],
                flashcards=[],
            )
            for highlight in view.highlights
        ],
    )


# Gated per route: only the KOReader plugin pushes, the rest serves the web app.
@router.post(
    "/reading_sessions/push",
    response_model=ReadingSessionPushResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_koreader_plugin)],
    responses=UPGRADE_REQUIRED_RESPONSES | EPUB_UNAVAILABLE_RESPONSES,
)
async def push_reading_sessions(
    request: ReadingSessionPushRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: ReadingSessionPushUseCase = Depends(
        inject_use_case(lambda c: c.reading.reading_session_push_use_case)
    ),
) -> ReadingSessionPushResponse:
    """
    Store a Push of one book's Reading Sessions from KOReader.

    All Reading Sessions in a request must be for the same book.

    \f
    Args:
        request: The book's E-reader Book ID and its Reading Sessions
        use_case: ReadingSessionPushUseCase injected via dependency container

    Returns:
        ReadingSessionPushResponse with the Push's counts

    Raises:
        BookNotFoundError: If no book has this E-reader Book ID (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    reading_sessions = [
        PushedReadingSession(
            start_time=s.start_time,
            end_time=s.end_time,
            device_id=s.device_id,
            page_views=[
                XPointPageView(
                    xpoints=XPointRange.parse(p.start_xpoint, p.end_xpoint),
                    shown_at=p.shown_at,
                    duration_ms=p.duration_seconds * 1000,
                )
                for p in s.page_views
            ],
        )
        for s in request.reading_sessions
    ]

    result = await use_case.push_reading_sessions(
        ereader_book_id=request.ereader_book_id,
        reading_sessions=reading_sessions,
        user_id=current_user.id.value,
    )

    message_parts = []
    if result.created > 0:
        message_parts.append(
            f"Created {result.created} session{'s' if result.created != 1 else ''}"
        )
    if result.duplicates > 0:
        message_parts.append(
            f"{result.duplicates} duplicate{'s' if result.duplicates != 1 else ''}"
        )
    if result.refused > 0:
        message_parts.append(f"{result.refused} refused")

    message = ". ".join(message_parts) + "." if message_parts else "No sessions to process"

    return ReadingSessionPushResponse(
        message=message,
        book_id=result.book_id.value,
        created_count=result.created,
        duplicate_count=result.duplicates,
        refused_count=result.refused,
    )


@router.get(
    "/books/{book_id}/reading_sessions",
    response_model=PaginatedResponse[ReadingSession],
    status_code=status.HTTP_200_OK,
)
async def get_book_reading_sessions(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(30, ge=1, le=1000, description="Maximum Reading Sessions to return"),
    offset: int = Query(0, ge=0, description="Number of Reading Sessions to skip"),
    use_case: ReadingSessionQueryUseCase = Depends(
        inject_use_case(lambda c: c.reading.reading_session_query_use_case)
    ),
) -> PaginatedResponse[ReadingSession]:
    """
    Get Reading Sessions for a specific book.

    Returns Reading Sessions ordered by start time (newest first).

    \f
    Args:
        book_id: ID of the book
        limit: Maximum number of Reading Sessions
        offset: Pagination offset
        use_case: ReadingSessionQueryUseCase injected via dependency container

    Returns:
        PaginatedResponse with the Reading Sessions

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    page = await use_case.get_reading_sessions_for_book(
        book_id=book_id,
        user_id=current_user.id.value,
        limit=limit,
        offset=offset,
    )

    return PaginatedResponse[ReadingSession](
        items=[_build_reading_session_schema(view) for view in page.reading_sessions],
        total=page.total,
        offset=offset,
        limit=limit,
    )
