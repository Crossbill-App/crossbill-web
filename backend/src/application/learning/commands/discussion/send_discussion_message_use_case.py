import structlog

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.protocols.ai_chat_service import AIChatServiceProtocol
from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.domain.common.value_objects.ids import AIChatSessionId, UserId
from src.domain.learning.exceptions import AIChatSessionNotFoundError

logger = structlog.get_logger(__name__)


class SendDiscussionMessageUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        ai_chat_service: AIChatServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.ai_chat_service = ai_chat_service

    async def send(self, ai_chat_session_id: int, user_message: str, user_id: int) -> str:
        """Send a message to an existing discussion session.

        Returns:
            The AI response message.
        """
        ai_chat_session_id_vo = AIChatSessionId(ai_chat_session_id)
        user_id_vo = UserId(user_id)

        # 1. Load the AI chat session
        ai_chat_session = await self.ai_chat_session_repo.find_by_id(
            ai_chat_session_id_vo, user_id_vo
        )
        if not ai_chat_session:
            raise AIChatSessionNotFoundError(ai_chat_session_id)

        # 2. Run AI with message history
        usage_context = AIUsageContext(
            user_id=user_id_vo,
            task_type="chat",
            entity_type="chapter",
            entity_id=ai_chat_session.chapter_id.value,
        )
        ai_response, updated_history = await self.ai_chat_service.continue_chat(
            user_message, ai_chat_session.message_history, usage_context
        )

        # 3. Update the AI chat session
        await self.ai_chat_session_repo.update_message_history(
            ai_chat_session_id_vo, updated_history
        )

        logger.info(
            "discussion_message_sent",
            ai_chat_session_id=ai_chat_session_id,
        )

        return ai_response
