"""API routes for a book's chapters."""

from typing import Annotated

from fastapi import APIRouter, Depends
from starlette import status

from src.application.library.commands.chapters.star_chapter_use_case import StarChapterUseCase
from src.domain.identity import User
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.identity.dependencies import get_current_user

router = APIRouter(prefix="/chapters", tags=["chapters"])


@router.put("/{chapter_id}/star", status_code=status.HTTP_204_NO_CONTENT)
async def star_chapter(
    chapter_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: StarChapterUseCase = Depends(
        inject_use_case(lambda c: c.library.star_chapter_use_case)
    ),
) -> None:
    """Star a chapter. Starring a starred chapter changes nothing.

    \f
    Raises:
        ChapterNotFoundError: If the user has no such chapter (answers 404)
    """
    await use_case.set_starred(chapter_id, current_user.id.value, starred=True)


@router.delete("/{chapter_id}/star", status_code=status.HTTP_204_NO_CONTENT)
async def unstar_chapter(
    chapter_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: StarChapterUseCase = Depends(
        inject_use_case(lambda c: c.library.star_chapter_use_case)
    ),
) -> None:
    """Unstar a chapter. Unstarring one that is not starred changes nothing.

    \f
    Raises:
        ChapterNotFoundError: If the user has no such chapter (answers 404)
    """
    await use_case.set_starred(chapter_id, current_user.id.value, starred=False)
