"""AI-powered flashcard suggestions for chapters."""

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, status

from src.application.learning.queries.flashcard_suggestions import FlashcardSuggestion
from src.application.learning.queries.get_chapter_flashcard_suggestions_use_case import (
    GetChapterFlashcardSuggestionsUseCase,
)
from src.core import container
from src.domain.identity.entities.user import User
from src.infrastructure.common.dependencies import require_ai_enabled
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.epub_unavailable import EPUB_UNAVAILABLE_RESPONSES
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas import (
    ChapterFlashcardSuggestions,
    FlashcardSuggestionItem,
)

logger = structlog.get_logger(__name__)

router = APIRouter(prefix="/chapters", tags=["flashcards"])


@router.get(
    "/{chapter_id}/flashcard_suggestions",
    response_model=ChapterFlashcardSuggestions,
    status_code=status.HTTP_200_OK,
    responses=EPUB_UNAVAILABLE_RESPONSES,
)
@require_ai_enabled
async def get_chapter_flashcard_suggestions(
    chapter_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetChapterFlashcardSuggestionsUseCase = Depends(
        inject_use_case(container.learning.get_chapter_flashcard_suggestions_use_case)
    ),
) -> ChapterFlashcardSuggestions:
    """Suggest term and idea flashcards from the chapter's text, highlights, gist, digest answers and existing flashcards.

    Term suggestions ask what a term the chapter teaches means; idea suggestions
    are about its claims, mechanisms, distinctions, causes and effects. Nothing
    is saved.

    \f
    The terms come from one model request and the ideas from a second request
    in the same conversation, so they do not repeat the terms.

    Raises:
        ChapterNotFoundError: If the user has no such chapter (answers 404)
        BookNotFoundError: If the user has no such book (answers 404)
        EpubUnavailableError: If the book's stored EPUB is missing or cannot be read (answers 503)
    """
    suggestions = await use_case.get_suggestions(chapter_id, current_user.id.value)
    return ChapterFlashcardSuggestions(
        terms=_items(suggestions.terms), ideas=_items(suggestions.ideas)
    )


def _items(suggestions: list[FlashcardSuggestion]) -> list[FlashcardSuggestionItem]:
    return [FlashcardSuggestionItem(question=s.question, answer=s.answer) for s in suggestions]
