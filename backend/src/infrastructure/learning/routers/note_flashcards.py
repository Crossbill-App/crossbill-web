"""Flashcard endpoints scoped to notes."""

from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status

from src.application.learning.commands.flashcards.create_flashcard_for_note_use_case import (
    CreateFlashcardForNoteUseCase,
)
from src.core import container
from src.domain.identity import User
from src.domain.learning.value_objects.flashcard_origin import FlashcardOrigin
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas import (
    FlashcardCreateResponse,
    NoteFlashcardCreateRequest,
)
from src.infrastructure.learning.schemas.flashcard_builders import build_flashcard_schema

router = APIRouter(prefix="/notes", tags=["flashcards"])


@router.post(
    "/{note_id}/flashcards",
    response_model=FlashcardCreateResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_flashcard_for_note(
    note_id: int,
    request: NoteFlashcardCreateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: CreateFlashcardForNoteUseCase = Depends(
        inject_use_case(container.learning.create_flashcard_for_note_use_case)
    ),
) -> FlashcardCreateResponse:
    """
    Create a flashcard linked to a note.

    The flashcard is filed under the requested book (which must be linked to
    the note), or the note's first book when no book is given.

    \f
    Args:
        note_id: ID of the note
        request: Request containing question, answer and optional book_id
        use_case: CreateFlashcardForNoteUseCase injected via dependency container

    Returns:
        Created flashcard

    Raises:
        NoteNotFoundError: If the user has no such note (answers 404)
        ValidationError: If book_id is not linked to the note (answers 400)
    """
    flashcard_entity = await use_case.create_flashcard(
        note_id=note_id,
        user_id=current_user.id.value,
        question=request.question,
        answer=request.answer,
        book_id=request.book_id,
        origin=FlashcardOrigin(request.origin),
    )
    flashcard = build_flashcard_schema(flashcard_entity)
    return FlashcardCreateResponse(
        success=True,
        message="Flashcard created successfully",
        flashcard=flashcard,
    )
