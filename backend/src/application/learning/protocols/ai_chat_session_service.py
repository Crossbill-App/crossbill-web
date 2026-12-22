from dataclasses import dataclass
from typing import Protocol

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.protocols.ai_flashcard_service import AIFlashcardSuggestion
from src.domain.common.types import SerializedMessageHistory
from src.domain.common.value_objects.ids import HighlightId
from src.domain.learning.entities.ai_chat_session import AIChatSessionKind


@dataclass(frozen=True)
class AIChatSessionFlashcardSuggestion(AIFlashcardSuggestion):
    """A Flashcard Suggestion, with the highlight in the chapter it was made from, if any."""

    highlight_id: HighlightId | None


@dataclass(frozen=True)
class AIChatSessionReply:
    """The assistant's answer to one message, and the message history that now ends in it."""

    text: str
    flashcard_suggestions: list[AIChatSessionFlashcardSuggestion]
    message_history: SerializedMessageHistory


class AIChatSessionServiceProtocol(Protocol):
    async def continue_ai_chat_session(
        self,
        kind: AIChatSessionKind,
        user_message: str,
        message_history: SerializedMessageHistory,
        usage_context: AIUsageContext,
    ) -> AIChatSessionReply: ...
