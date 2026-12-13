from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.domain.common.value_objects.ids import AIChatSessionId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession
from src.domain.learning.exceptions import AIChatSessionNotFoundError


async def require_ai_chat_session(
    ai_chat_session_repository: AIChatSessionRepositoryProtocol,
    ai_chat_session_id: AIChatSessionId,
    user_id: UserId,
) -> AIChatSession:
    """Load a user's AI Chat Session, raising ``AIChatSessionNotFoundError`` when it is absent."""
    ai_chat_session = await ai_chat_session_repository.find_by_id(ai_chat_session_id, user_id)
    if ai_chat_session is None:
        raise AIChatSessionNotFoundError(ai_chat_session_id.value)
    return ai_chat_session
