"""Learning context schemas."""

from src.infrastructure.learning.schemas.flashcard_api_schemas import (
    FlashcardWithHighlight,
)
from src.infrastructure.learning.schemas.flashcard_schemas import (
    BooksWithDueFlashcards,
    ChapterFlashcardSuggestions,
    DueFlashcard,
    Flashcard,
    FlashcardCreateRequest,
    FlashcardCreateResponse,
    FlashcardReviewRequest,
    FlashcardStatusRequest,
    FlashcardSuggestionItem,
    FlashcardUpdateRequest,
    FlashcardUpdateResponse,
    NoteFlashcardCreateRequest,
    RatingPreviews,
)

__all__ = [
    "BooksWithDueFlashcards",
    "ChapterFlashcardSuggestions",
    "DueFlashcard",
    "Flashcard",
    "FlashcardCreateRequest",
    "FlashcardCreateResponse",
    "FlashcardReviewRequest",
    "FlashcardStatusRequest",
    "FlashcardSuggestionItem",
    "FlashcardUpdateRequest",
    "FlashcardUpdateResponse",
    "FlashcardWithHighlight",
    "NoteFlashcardCreateRequest",
    "RatingPreviews",
]
