from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status

from src.application.learning.commands.flashcards.create_flashcard_for_book_use_case import (
    CreateFlashcardForBookUseCase,
)
from src.application.learning.queries.book_flashcards import (
    FlashcardHighlightView,
    FlashcardWithHighlightView,
)
from src.application.learning.queries.get_flashcards_by_book_use_case import (
    GetFlashcardsByBookUseCase,
)
from src.core import container
from src.domain.identity import User
from src.domain.learning.value_objects.flashcard_origin import FlashcardOrigin
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.schemas import CollectionResponse
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas import (
    FlashcardCreateRequest,
    FlashcardCreateResponse,
    FlashcardWithHighlight,
)
from src.infrastructure.learning.schemas.flashcard_builders import (
    build_flashcard_schema,
)
from src.infrastructure.reading.schemas import (
    HighlightLabel,
    HighlightResponseBase,
)
from src.infrastructure.tagging.schemas import TagInBook

router = APIRouter(prefix="/books", tags=["flashcards"])


@router.post(
    "/{book_id}/flashcards",
    response_model=FlashcardCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_flashcard_for_book(
    book_id: int,
    request: FlashcardCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: CreateFlashcardForBookUseCase = Depends(
        inject_use_case(container.learning.create_flashcard_for_book_use_case)
    ),
) -> FlashcardCreateResponse:
    """
    Create a standalone flashcard for a book (without a highlight).

    This creates a flashcard that is associated with a book but not tied
    to any specific highlight. It may be filed under one of the book's chapters.

    \f
    Args:
        book_id: ID of the book
        request: Request containing question, answer, optional chapter_id and origin
        use_case: CreateFlashcardForBookUseCase injected via dependency container

    Returns:
        Created flashcard

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
        ChapterNotFoundError: If chapter_id names no chapter of the book (answers 404)
    """
    flashcard_entity = await use_case.create_flashcard(
        book_id=book_id,
        user_id=current_user.id.value,
        question=request.question,
        answer=request.answer,
        chapter_id=request.chapter_id,
        origin=FlashcardOrigin(request.origin),
    )
    flashcard = build_flashcard_schema(flashcard_entity)
    return FlashcardCreateResponse(
        success=True,
        message="Flashcard created successfully",
        flashcard=flashcard,
    )


@router.get(
    "/{book_id}/flashcards",
    response_model=CollectionResponse[FlashcardWithHighlight],
    status_code=status.HTTP_200_OK,
)
async def get_flashcards_for_book(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetFlashcardsByBookUseCase = Depends(
        inject_use_case(container.learning.get_flashcards_by_book_use_case)
    ),
) -> CollectionResponse[FlashcardWithHighlight]:
    """
    Get all flashcards for a book with embedded highlight data.

    Returns all flashcards ordered by creation date (newest first).

    \f
    Args:
        book_id: ID of the book
        use_case: GetFlashcardsByBookUseCase injected via dependency container

    Returns:
        List of flashcards with highlight data for the book

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    view = await use_case.get_flashcards(book_id, current_user.id.value)
    return CollectionResponse[FlashcardWithHighlight](
        items=[_flashcard_schema(flashcard) for flashcard in view]
    )


def _highlight_schema(view: FlashcardHighlightView) -> HighlightResponseBase:
    """Render the highlight embedded in a flashcard row."""
    return HighlightResponseBase(
        id=view.id,
        book_id=view.book_id,
        chapter_id=view.chapter_id,
        text=view.text,
        datetime=view.datetime,
        chapter=view.chapter_name,
        chapter_number=view.chapter_number,
        label=HighlightLabel(
            color=view.label.color,
            text=view.label.text,
            color_code=view.label.color_code,
        )
        if view.label
        else None,
        created_at=view.created_at,
        updated_at=view.updated_at,
        tags=[
            TagInBook(id=tag.id, name=tag.name, tag_group_id=tag.tag_group_id) for tag in view.tags
        ],
    )


def _flashcard_schema(view: FlashcardWithHighlightView) -> FlashcardWithHighlight:
    """Render one flashcard row of the book's flashcard list."""
    highlight = _highlight_schema(view.highlight) if view.highlight else None
    return FlashcardWithHighlight.model_validate(vars(view) | {"highlight": highlight})
