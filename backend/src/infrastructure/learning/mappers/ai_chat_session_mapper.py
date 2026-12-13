"""Mapper for AIChatSession ORM <-> Domain conversion."""

from src.domain.common.value_objects.ids import AIChatSessionId, ChapterId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSession, AIChatSessionKind
from src.infrastructure.common.mappers import orm_id
from src.infrastructure.learning.orm.ai_chat_session_model import (
    AIChatSession as AIChatSessionModel,
)


class AIChatSessionMapper:
    """Mapper for AIChatSession ORM <-> Domain conversion."""

    def to_domain(self, model: AIChatSessionModel) -> AIChatSession:
        """Convert ORM model to domain entity."""
        return AIChatSession.create_with_id(
            id=AIChatSessionId(model.id),
            user_id=UserId(model.user_id),
            chapter_id=ChapterId(model.chapter_id),
            kind=AIChatSessionKind(model.session_type),
            message_history=model.message_history,
            created_at=model.created_at,
        )

    def to_orm(self, entity: AIChatSession) -> AIChatSessionModel:
        """Convert domain entity to ORM model."""
        return AIChatSessionModel(
            id=orm_id(entity.id),
            user_id=entity.user_id.value,
            chapter_id=entity.chapter_id.value,
            session_type=entity.kind.value,
            message_history=entity.message_history,
            created_at=entity.created_at,
        )
