from typing import Protocol

from src.application.ai.ai_usage_context import AIUsageContext
from src.domain.common.types import SerializedMessageHistory
from src.domain.learning.entities.ai_chat_session import AIChatSessionKind


class AIChatSessionServiceProtocol(Protocol):
    async def continue_ai_chat_session(
        self,
        kind: AIChatSessionKind,
        user_message: str,
        message_history: SerializedMessageHistory,
        usage_context: AIUsageContext,
    ) -> tuple[str, SerializedMessageHistory]: ...
