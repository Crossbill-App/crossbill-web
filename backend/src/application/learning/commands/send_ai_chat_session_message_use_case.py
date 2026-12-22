import structlog

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.commands.require_ai_chat_session import require_ai_chat_session
from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.learning.protocols.ai_chat_session_service import (
    AIChatSessionReply,
    AIChatSessionServiceProtocol,
)
from src.domain.common.value_objects.ids import AIChatSessionId, UserId

logger = structlog.get_logger(__name__)


class SendAIChatSessionMessageUseCase:
    def __init__(
        self,
        ai_chat_session_repository: AIChatSessionRepositoryProtocol,
        ai_chat_session_service: AIChatSessionServiceProtocol,
    ) -> None:
        self.ai_chat_session_repo = ai_chat_session_repository
        self.ai_chat_session_service = ai_chat_session_service

    async def send(
        self, ai_chat_session_id: int, user_message: str, user_id: int
    ) -> AIChatSessionReply:
        """Send a message to an AI Chat Session and return the assistant's reply."""
        ai_chat_session_id_vo = AIChatSessionId(ai_chat_session_id)
        user_id_vo = UserId(user_id)

        ai_chat_session = await require_ai_chat_session(
            self.ai_chat_session_repo, ai_chat_session_id_vo, user_id_vo
        )
        usage_context = AIUsageContext(
            user_id=user_id_vo,
            task_type=ai_chat_session.kind.value,
            entity_type="chapter",
            entity_id=ai_chat_session.chapter_id.value,
        )
        reply = await self.ai_chat_session_service.continue_ai_chat_session(
            ai_chat_session.kind,
            user_message,
            ai_chat_session.message_history,
            chapter_id=ai_chat_session.chapter_id,
            user_id=ai_chat_session.user_id,
            usage_context=usage_context,
        )
        await self.ai_chat_session_repo.update_message_history(
            ai_chat_session_id_vo, reply.message_history
        )

        logger.info(
            "ai_chat_session_message_sent",
            ai_chat_session_id=ai_chat_session_id,
            kind=ai_chat_session.kind.value,
        )

        return reply
