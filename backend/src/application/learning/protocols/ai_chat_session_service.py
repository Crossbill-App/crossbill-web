from dataclasses import dataclass
from typing import Literal, Protocol

from src.application.ai.ai_usage_context import AIUsageContext
from src.application.learning.protocols.ai_chat_session_sources import CitedSource
from src.application.learning.protocols.ai_flashcard_service import AIFlashcardSuggestion
from src.domain.common.types import SerializedMessageHistory
from src.domain.common.value_objects.ids import ChapterId, HighlightId, UserId
from src.domain.learning.entities.ai_chat_session import AIChatSessionKind
from src.domain.notes.entities.note import NoteKind

#: A gist is the user's own words, and a reflection belongs to the Book Reflection.
NoteSuggestionKind = Literal[NoteKind.CHARACTER, NoteKind.TERM, NoteKind.CONCEPT, NoteKind.OTHER]


@dataclass(frozen=True)
class AIChatSessionFlashcardSuggestion(AIFlashcardSuggestion):
    """A Flashcard Suggestion, with the highlight in the chapter it was made from, if any."""

    highlight_id: HighlightId | None


@dataclass(frozen=True)
class AIChatSessionNoteSuggestion:
    """A Note Suggestion, with the highlights in the chapter it builds on."""

    title: str
    body: str
    kind: NoteSuggestionKind
    highlight_ids: tuple[HighlightId, ...]


@dataclass(frozen=True)
class AIChatSessionReply:
    """The assistant's answer to one message, and the message history that now ends in it."""

    text: str
    #: In the order the text first cites them.
    sources: list[CitedSource]
    flashcard_suggestions: list[AIChatSessionFlashcardSuggestion]
    note_suggestions: list[AIChatSessionNoteSuggestion]
    message_history: SerializedMessageHistory


class AIChatSessionServiceProtocol(Protocol):
    async def continue_ai_chat_session(
        self,
        kind: AIChatSessionKind,
        user_message: str,
        message_history: SerializedMessageHistory,
        *,
        chapter_id: ChapterId,
        user_id: UserId,
        usage_context: AIUsageContext,
    ) -> AIChatSessionReply: ...
