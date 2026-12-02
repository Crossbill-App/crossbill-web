"""API routes for highlights management."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.application.reading.commands.highlights.change_highlight_color_use_case import (
    ChangeHighlightColorUseCase,
)
from src.application.reading.commands.highlights.highlight_delete_use_case import (
    HighlightDeleteUseCase,
)
from src.application.reading.commands.highlights.highlight_upload_use_case import (
    HighlightUploadData,
    HighlightUploadUseCase,
)
from src.application.reading.queries.highlight_search import (
    SearchChapterView,
)
from src.application.reading.queries.highlight_search_use_case import (
    HighlightSearchUseCase,
)
from src.core import container
from src.domain.identity.entities.user import User
from src.infrastructure.common.client_version import (
    UPGRADE_REQUIRED_RESPONSES,
    require_koreader_plugin,
)
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.reading.schemas import (
    BookHighlightSearchResponse,
    ChapterWithHighlights,
    HighlightColorChange,
    HighlightDeleteRequest,
    HighlightDeleteResponse,
    HighlightLabel,
    HighlightSyncRequest,
    HighlightSyncResponse,
)
from src.infrastructure.reading.schemas.highlight_builders import build_highlight_schema

router = APIRouter(prefix="", tags=["highlights"])


def _build_chapter_schema(chapter: SearchChapterView) -> ChapterWithHighlights:
    """Build the ChapterWithHighlights schema from the search read model.

    Search rows carry no parent chapter or start position, and never have.
    """
    return ChapterWithHighlights(
        id=chapter.id,
        name=chapter.name,
        chapter_number=chapter.chapter_number,
        parent_id=None,
        start_position=None,
        highlights=[build_highlight_schema(highlight) for highlight in chapter.highlights],
        created_at=chapter.created_at,
        updated_at=chapter.updated_at,
    )


# Gated per route: only the KOReader plugin syncs, the rest serves the web app.
@router.post(
    "/highlights/sync",
    response_model=HighlightSyncResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_koreader_plugin)],
    responses=UPGRADE_REQUIRED_RESPONSES,
)
# The path this endpoint was born under, kept until plugins calling it are gone.
@router.post(
    "/highlights/upload",
    operation_id="upload_highlights",
    response_model=HighlightSyncResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_koreader_plugin)],
    responses=UPGRADE_REQUIRED_RESPONSES,
    deprecated=True,
)
async def sync_highlights(
    request: HighlightSyncRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: HighlightUploadUseCase = Depends(
        inject_use_case(container.reading.highlight_upload_use_case)
    ),
) -> HighlightSyncResponse:
    """
    Sync highlights from KOReader.

    Creates or updates book record and adds highlights with automatic deduplication.
    Duplicates are identified by book and highlighted text alone: a highlight's
    timestamps say when the device made and edited it, and take no part in
    deciding whether it is the same highlight.

    ``removed_ids`` carries the highlights the reader deleted on the device:
    they are withheld from every device's pull and stay whole on the web.

    A highlight flagged ``is_new`` was created on the device after its last
    pull, so a duplicate of a removed or deleted highlight is a deliberate
    re-highlight and brings that highlight back.

    Args:
        request: Highlight sync request containing book metadata and highlights

    Returns:
        HighlightSyncResponse with sync statistics

    Raises:
        HTTPException: If the sync fails due to server error
    """
    highlight_data_list = [
        HighlightUploadData(
            text=h.text,
            chapter_number=h.chapter_number,
            chapter=h.chapter,
            start_xpoint=h.start_xpoint,
            end_xpoint=h.end_xpoint,
            page=h.page,
            color=h.color,
            drawer=h.drawer,
            datetime=h.datetime,
            datetime_updated=h.datetime_updated,
            koreader_note=h.note,
            is_new=h.is_new,
        )
        for h in request.highlights
    ]

    result = await use_case.upload_highlights(
        client_book_id=request.client_book_id,
        highlight_data_list=highlight_data_list,
        user_id=current_user.id.value,
        device_id=request.device_id,
        removed_ids=request.removed_ids,
    )

    return HighlightSyncResponse(
        success=True,
        message="Successfully synced highlights",
        book_id=0,  # TODO: Return actual book_id from service if needed
        highlights_created=result.created,
        highlights_skipped=result.skipped,
        highlights_removed=result.removed_from_devices,
        highlights_refused=result.refused,
    )


@router.get(
    "/books/{book_id}/highlights",
    response_model=BookHighlightSearchResponse,
    status_code=status.HTTP_200_OK,
)
async def search_book_highlights(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    search_text: str = Query(
        ...,
        alias="searchText",
        min_length=1,
        description="Text to search for in highlights",
    ),
    use_case: HighlightSearchUseCase = Depends(
        inject_use_case(container.reading.highlight_search_use_case)
    ),
) -> BookHighlightSearchResponse:
    """
    Search for highlights in book using full-text search.

    Searches across all highlight text using PostgreSQL full-text search.
    Results are ranked by relevance and excludes soft-deleted highlights.
    """
    view = await use_case.search_book_highlights(book_id, current_user.id.value, search_text)
    return BookHighlightSearchResponse(
        chapters=[_build_chapter_schema(chapter) for chapter in view.chapters],
        total=view.total,
    )


@router.delete(
    "/books/{book_id}/highlight",
    response_model=HighlightDeleteResponse,
    status_code=status.HTTP_200_OK,
)
async def delete_highlights(
    book_id: int,
    request: HighlightDeleteRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: HighlightDeleteUseCase = Depends(
        inject_use_case(container.reading.highlight_delete_use_case)
    ),
) -> HighlightDeleteResponse:
    """
    Soft delete highlights from a book.

    This performs a soft delete by marking the highlights as deleted.
    When syncing highlights, deleted highlights will not be recreated,
    ensuring that user deletions persist across syncs.

    Args:
        book_id: ID of the book
        request: Request containing list of highlight IDs to delete

    Returns:
        HighlightDeleteResponse with deletion status and count

    Raises:
        HTTPException: If book is not found or deletion fails
        :param use_case:
    """
    deleted_count = await use_case.delete_highlights(
        book_id, request.highlight_ids, current_user.id.value
    )
    return HighlightDeleteResponse(
        success=True,
        message=f"Successfully deleted {deleted_count} highlight(s)",
        deleted_count=deleted_count,
    )


@router.patch(
    "/books/{book_id}/highlights/{highlight_id}/color",
    response_model=HighlightLabel,
    status_code=status.HTTP_200_OK,
)
async def change_highlight_color(
    book_id: int,
    highlight_id: int,
    request: HighlightColorChange,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: ChangeHighlightColorUseCase = Depends(
        inject_use_case(container.reading.change_highlight_color_use_case)
    ),
) -> HighlightLabel:
    """Draw one highlight in another of KOReader's colours.

    Only this highlight moves. The label naming a colour belongs to the style
    every highlight of that colour in the book shares, so recolouring one of
    them files it under another style rather than repainting the rest.

    Returns:
        The label the highlight now resolves to, ready to draw it with.
    """
    highlight, resolved = await use_case.execute(
        book_id=book_id,
        highlight_id=highlight_id,
        user_id=current_user.id.value,
        device_color=request.device_color,
        device_style=request.device_style,
    )
    return HighlightLabel(
        highlight_style_id=highlight.highlight_style_id.value
        if highlight.highlight_style_id
        else None,
        text=resolved.label if resolved else None,
        ui_color=resolved.ui_color if resolved else None,
    )
