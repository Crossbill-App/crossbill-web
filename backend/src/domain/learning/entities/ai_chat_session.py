from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

from src.domain.common.entity import Entity
from src.domain.common.types import SerializedMessageHistory
from src.domain.common.value_objects.ids import AIChatSessionId, ChapterId, UserId


class AIChatSessionKind(StrEnum):
    """Which flow an AI Chat Session follows."""

    QUIZ = "quiz"
    DISCUSSION = "discussion"
    QUESTION_DISCUSSION = "question_discussion"


@dataclass
class AIChatSession(Entity[AIChatSessionId]):
    """A conversation between the user and the assistant about a chapter."""

    id: AIChatSessionId
    user_id: UserId
    chapter_id: ChapterId
    kind: AIChatSessionKind
    message_history: SerializedMessageHistory
    created_at: datetime

    @classmethod
    def create(
        cls,
        user_id: UserId,
        chapter_id: ChapterId,
        kind: AIChatSessionKind,
        created_at: datetime,
    ) -> "AIChatSession":
        return cls(
            id=AIChatSessionId.generate(),
            user_id=user_id,
            chapter_id=chapter_id,
            kind=kind,
            message_history=[],
            created_at=created_at,
        )

    @classmethod
    def create_with_id(
        cls,
        *,
        id: AIChatSessionId,
        user_id: UserId,
        chapter_id: ChapterId,
        kind: AIChatSessionKind,
        message_history: SerializedMessageHistory,
        created_at: datetime,
    ) -> "AIChatSession":
        return cls(
            id=id,
            user_id=user_id,
            chapter_id=chapter_id,
            kind=kind,
            message_history=message_history,
            created_at=created_at,
        )
