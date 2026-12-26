"""API routes for highlights management."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from src.application.reading.commands.highlights.change_highlight_color_use_case import (
    ChangeHighlightColorUseCase,
)
from src.application.reading.commands.highlights.highlight_delete_use_case import (
    HighlightDeleteUseCase,
)
from src.application.reading.commands.highlights.highlight_push_use_case import (
    HighlightPushUseCase,
    PushedHighlight,
)
from src.application.reading.commands.highlights.star_highlight_use_case import (
    StarHighlightUseCase,
)
from src.application.reading.queries.highlight_search import (
    SearchChapterView,
)
from src.application.reading.queries.highlight_search_use_case import (
    HighlightSearchUseCase,
)
from src.domain.identity.entities.user import User
from src.domain.reading.value_objects.highlight_label import color_code_for
from src.infrastructure.common.client_version import (
    UPGRADE_REQUIRED_RESPONSES,
    require_koreader_plugin,
)
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.epub_unavailable import EPUB_UNAVAILABLE_RESPONSES
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.reading.schemas import (
    BookHighlightSearchResponse,
    ChapterWithHighlights,
    HighlightColorChange,
    HighlightDeleteRequest,
    HighlightDeleteResponse,
    HighlightLabel,
    HighlightPushRequest,
    HighlightPushResponse,
)
from src.infrastructure.reading.schemas.highlight_builders import build_highlight_schema

router = APIRouter(prefix="", tags=["highlights"])


def _build_chapter_schema(chapter: SearchChapterView) -> ChapterWithHighlights:
    """Build the ChapterWithHighlights schema from the search read model.

    Search rows carry no parent chapter, and never have.
    """
    return ChapterWithHighlights(
        id=chapter.id,
        name=chapter.name,
        chapter_number=chapter.chapter_number,
        parent_id=None,
        highlights=[build_highlight_schema(highlight) for highlight in chapter.highlights],
        created_at=chapter.created_at,
        updated_at=chapter.updated_at,
    )


# Gated per route: only the KOReader plugin pushes, the rest serves the web app.
@router.post(
    "/highlights/push",
    response_model=HighlightPushResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_koreader_plugin)],
    responses=UPGRADE_REQUIRED_RESPONSES | EPUB_UNAVAILABLE_RESPONSES,
)
async def push_highlights(
    request: HighlightPushRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: HighlightPushUseCase = Depends(
        inject_use_case(lambda c: c.reading.highlight_push_use_case)
    ),
) -> HighlightPushResponse:
    """
    Store a Push of one book's highlights from an e-reader.

    Adds highlights to the book its E-reader Book ID names, with automatic deduplication.
    Duplicates are identified by book and highlighted text alone: a highlight's
    timestamps say when the e-reader made and edited it, and take no part in
    deciding whether it is the same highlight.

    ``withheld_ids`` carries the highlights the reader deleted on the e-reader:
    they are withheld from every e-reader's pull and stay whole on the web.

    A highlight flagged ``revive`` was created on the e-reader after its last
    pull, so a duplicate of a Withheld or deleted highlight is a deliberate
    re-highlight and brings that highlight back.

    \f
    Args:
        request: The book's E-reader Book ID, its highlights and the ids to withhold
        use_case: HighlightPushUseCase injected via dependency container

    Returns:
        HighlightPushResponse with the Push's counts

    Raises:
        BookNotFoundError: If no book has this E-reader Book ID (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    highlights = [
        PushedHighlight(
            text=h.text,
            start_xpoint=h.start_xpoint,
            end_xpoint=h.end_xpoint,
            color=h.color,
            drawing_style=h.drawing_style,
            datetime=h.datetime,
            ereader_updated_at=h.ereader_updated_at,
            highlight_note=h.highlight_note,
            revive=h.revive,
        )
        for h in request.highlights
    ]

    result = await use_case.push_highlights(
        ereader_book_id=request.ereader_book_id,
        highlights=highlights,
        user_id=current_user.id.value,
        device_id=request.device_id,
        ids_to_withhold=request.withheld_ids,
    )

    return HighlightPushResponse(
        highlights_created=result.created,
        highlights_duplicate=result.duplicates,
        highlights_withheld=result.withheld,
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
        inject_use_case(lambda c: c.reading.highlight_search_use_case)
    ),
) -> BookHighlightSearchResponse:
    """
    Search for highlights in book using full-text search.

    Of the 100 most relevant live highlights whose text matches, returns those
    inside a chapter, grouped by chapter in book order.

    \f
    Args:
        book_id: ID of the book
        search_text: Text to search for in highlights
        use_case: HighlightSearchUseCase injected via dependency container

    Returns:
        BookHighlightSearchResponse with the matches grouped by chapter

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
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
        inject_use_case(lambda c: c.reading.highlight_delete_use_case)
    ),
) -> HighlightDeleteResponse:
    """
    Delete highlights from a book.

    This marks the highlights as deleted and keeps their rows, takes their
    Stars away and deletes their flashcards. A Push does not recreate a deleted
    highlight unless the e-reader sends it flagged ``revive``, which brings the
    highlight back without its Star and flashcards. IDs that name no live
    highlight of the book are skipped and left out of the count.

    \f
    Args:
        book_id: ID of the book
        request: Request containing list of highlight IDs to delete
        use_case: HighlightDeleteUseCase injected via dependency container

    Returns:
        HighlightDeleteResponse with deletion status and count

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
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
        inject_use_case(lambda c: c.reading.change_highlight_color_use_case)
    ),
) -> HighlightLabel:
    """Draw one highlight in another of KOReader's nine colours.

    Only this highlight changes, and it then wears the label its new colour has
    in the book. A colour outside the nine is refused with 422.

    \f
    Args:
        book_id: ID of the book
        highlight_id: ID of the highlight whose Colour changes
        request: The colour, and optionally the drawing style, to draw the highlight with
        use_case: ChangeHighlightColorUseCase injected via dependency container

    Returns:
        The label the highlight now resolves to, ready to draw it with.

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
        HighlightNotFoundError: If the book holds no such live highlight (answers 404)
    """
    highlight, label = await use_case.execute(
        book_id=book_id,
        highlight_id=highlight_id,
        user_id=current_user.id.value,
        color=request.color,
        drawing_style=request.drawing_style,
    )
    return HighlightLabel(
        color=highlight.color, text=label, color_code=color_code_for(highlight.color)
    )


@router.put(
    "/books/{book_id}/highlights/{highlight_id}/star",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def star_highlight(
    book_id: int,
    highlight_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: StarHighlightUseCase = Depends(
        inject_use_case(lambda c: c.reading.star_highlight_use_case)
    ),
) -> None:
    """Star a highlight. Starring a starred highlight changes nothing.

    \f
    Raises:
        BookNotFoundError: If the book is not found (answers 404)
        HighlightNotFoundError: If the book holds no such live highlight (answers 404)
    """
    await use_case.set_starred(book_id, highlight_id, current_user.id.value, starred=True)


@router.delete(
    "/books/{book_id}/highlights/{highlight_id}/star",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def unstar_highlight(
    book_id: int,
    highlight_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: StarHighlightUseCase = Depends(
        inject_use_case(lambda c: c.reading.star_highlight_use_case)
    ),
) -> None:
    """Unstar a highlight. Unstarring one that is not starred changes nothing.

    \f
    Raises:
        BookNotFoundError: If the book is not found (answers 404)
        HighlightNotFoundError: If the book holds no such live highlight (answers 404)
    """
    await use_case.set_starred(book_id, highlight_id, current_user.id.value, starred=False)
