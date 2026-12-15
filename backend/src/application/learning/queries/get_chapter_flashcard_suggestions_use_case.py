"""Use case for AI-generated flashcard suggestions for a chapter."""

import structlog

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.protocols.ai_flashcard_service import (
    AIFlashcardServiceProtocol,
)
from src.application.learning.queries.flashcard_suggestions import FlashcardSuggestion
from src.application.learning.services.chapter_generation_input import (
    ChapterGenerationInputBuilder,
)
from src.domain.common.value_objects.ids import ChapterId, UserId

logger = structlog.get_logger(__name__)


class GetChapterFlashcardSuggestionsUseCase:
    def __init__(
        self,
        generation_input_builder: ChapterGenerationInputBuilder,
        ai_flashcard_service: AIFlashcardServiceProtocol,
    ) -> None:
        self.generation_input_builder = generation_input_builder
        self.ai_flashcard_service = ai_flashcard_service

    async def get_suggestions(self, chapter_id: int, user_id: int) -> list[FlashcardSuggestion]:
        generation_input = await self.generation_input_builder.build(
            ChapterId(chapter_id), UserId(user_id)
        )
        usage_context = AIUsageContext(
            user_id=UserId(user_id),
            task_type="flashcard_suggestions",
            entity_type="chapter",
            entity_id=chapter_id,
        )
        ai_suggestions = await self.ai_flashcard_service.generate_chapter_flashcard_suggestions(
            generation_input, usage_context
        )

        suggestions = [
            FlashcardSuggestion(question=s.question, answer=s.answer) for s in ai_suggestions
        ]
        logger.info(
            "chapter_flashcard_suggestions_generated",
            chapter_id=chapter_id,
            suggestion_count=len(suggestions),
        )
        return suggestions
