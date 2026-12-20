"""API routes for book reflections."""

from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status

from src.application.reflection.commands.upsert_book_reflection_use_case import (
    UpsertBookReflectionUseCase,
)
from src.application.reflection.queries.get_book_reflection_use_case import (
    GetBookReflectionUseCase,
)
from src.core import container
from src.domain.identity import User
from src.domain.reflection.entities.book_reflection import BookReflection as BookReflectionEntity
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.reflection.schemas import (
    BookReflectionResponse,
    BookReflectionUpdateRequest,
    answer_field,
)

router = APIRouter(prefix="/books", tags=["reflections"])


def _reflection_to_schema(entity: BookReflectionEntity) -> BookReflectionResponse:
    """Convert a BookReflection domain entity to its response schema."""
    return BookReflectionResponse(
        book_id=entity.book_id.value,
        note_ids=[note_id.value for note_id in entity.note_ids],
        **{answer_field(question): note_id.value for question, note_id in entity.answers.items()},
    )


@router.get(
    "/{book_id}/reflection",
    response_model=BookReflectionResponse,
    status_code=status.HTTP_200_OK,
)
async def get_book_reflection(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetBookReflectionUseCase = Depends(
        inject_use_case(container.reflection.get_book_reflection_use_case)
    ),
) -> BookReflectionResponse:
    reflection = await use_case.get_reflection(book_id=book_id, user_id=current_user.id.value)
    return _reflection_to_schema(reflection)


@router.put(
    "/{book_id}/reflection",
    response_model=BookReflectionResponse,
    status_code=status.HTTP_200_OK,
)
async def upsert_book_reflection(
    book_id: int,
    request: BookReflectionUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: UpsertBookReflectionUseCase = Depends(
        inject_use_case(container.reflection.upsert_book_reflection_use_case)
    ),
) -> BookReflectionResponse:
    reflection = await use_case.upsert_reflection(
        book_id=book_id,
        user_id=current_user.id.value,
        answers=request.answers(),
        note_ids=request.note_ids,
    )
    return _reflection_to_schema(reflection)
