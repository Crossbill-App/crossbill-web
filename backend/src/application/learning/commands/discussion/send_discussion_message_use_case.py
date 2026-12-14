import structlog

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.commands.require_ai_chat_session import require_ai_chat_session
from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.learning.protocols.ai_discussion_service import AIDiscussionServiceProtocol
from src.domain.common.value_objects.ids import AIChatSessionId, UserId

logger = structlog.get_logger(__name__)


class SendDiscussionMessageUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        ai_discussion_service: AIDiscussionServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.ai_discussion_service = ai_discussion_service

    async def send(self, ai_chat_session_id: int, user_message: str, user_id: int) -> str:
        """Send a message to an existing discussion session.

        Returns:
            The AI response message.
        """
        ai_chat_session_id_vo = AIChatSessionId(ai_chat_session_id)
        user_id_vo = UserId(user_id)

        # 1. Load the AI Chat Session
        ai_chat_session = await require_ai_chat_session(
            self.ai_chat_session_repo, ai_chat_session_id_vo, user_id_vo
        )

        # 2. Run AI with message history
        usage_context = AIUsageContext(
            user_id=user_id_vo,
            task_type="discussion",
            entity_type="chapter",
            entity_id=ai_chat_session.chapter_id.value,
        )
        ai_response, updated_history = await self.ai_discussion_service.continue_discussion(
            user_message, ai_chat_session.message_history, usage_context
        )

        # 3. Update the AI Chat Session
        await self.ai_chat_session_repo.update_message_history(
            ai_chat_session_id_vo, updated_history
        )

        logger.info(
            "discussion_message_sent",
            ai_chat_session_id=ai_chat_session_id,
        )

        return ai_response
