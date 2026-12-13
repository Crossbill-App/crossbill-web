"""Protocol for AIChatSession repository in learning context."""

from typing import Protocol

from src.domain.common.types import SerializedMessageHistory
from src.domain.common.value_objects.ids import AIChatSessionId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession


class AIChatSessionRepositoryProtocol(Protocol):
    """Protocol for AIChatSession repository operations in learning context."""

    async def create(self, ai_chat_session: AIChatSession) -> AIChatSession: ...

    async def find_by_id(
        self, ai_chat_session_id: AIChatSessionId, user_id: UserId
    ) -> AIChatSession | None: ...

    async def update_message_history(
        self,
        ai_chat_session_id: AIChatSessionId,
        message_history: SerializedMessageHistory,
    ) -> None: ...
