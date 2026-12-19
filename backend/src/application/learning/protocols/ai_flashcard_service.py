from dataclasses import dataclass
from typing import Protocol

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.protocols.chapter_generation_context import ChapterGenerationInput


@dataclass(frozen=True)
class AIFlashcardSuggestion:
    question: str
    answer: str


@dataclass(frozen=True)
class AIChapterFlashcardSuggestions:
    """A chapter's suggestions by kind."""

    terms: list[AIFlashcardSuggestion]
    ideas: list[AIFlashcardSuggestion]


class AIFlashcardServiceProtocol(Protocol):
    async def generate_flashcard_suggestions(
        self, content: str, usage_context: AIUsageContext
    ) -> list[AIFlashcardSuggestion]: ...

    async def generate_chapter_flashcard_suggestions(
        self, generation_input: ChapterGenerationInput, usage_context: AIUsageContext
    ) -> AIChapterFlashcardSuggestions: ...
