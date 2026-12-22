from typing import Protocol

from src.domain.common.types import SerializedMessageHistory
from src.domain.reading.entities.chapter_digest import AnsweredDigestQuestion


class AIQuestionDiscussionServiceProtocol(Protocol):
    def seed_question_discussion_context(
        self,
        chapter_content: str,
        question: AnsweredDigestQuestion,
        assistant_opener: str,
        *,
        chapter_id: int,
    ) -> SerializedMessageHistory: ...
