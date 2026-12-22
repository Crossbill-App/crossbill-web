from typing import Protocol

from src.domain.common.types import SerializedMessageHistory


class AIDiscussionServiceProtocol(Protocol):
    def seed_discussion_context(
        self, chapter_content: str, assistant_opener: str, *, chapter_id: int
    ) -> SerializedMessageHistory: ...
