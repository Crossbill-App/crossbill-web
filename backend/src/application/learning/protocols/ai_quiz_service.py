from typing import Protocol

from src.application.ai.ai_usage_context import AIUsageContext
from src.domain.common.types import SerializedMessageHistory
from src.domain.common.value_objects.ids import ChapterId, UserId


class AIQuizServiceProtocol(Protocol):
    async def start_quiz(
        self,
        chapter_content: str,
        question_count: int,
        *,
        chapter_id: ChapterId,
        user_id: UserId,
        usage_context: AIUsageContext,
    ) -> tuple[str, SerializedMessageHistory]: ...
