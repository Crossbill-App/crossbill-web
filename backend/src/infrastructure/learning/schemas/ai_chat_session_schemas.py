from pydantic import BaseModel, Field

from src.application.learning.protocols.ai_chat_session_service import NoteSuggestionKind
from src.infrastructure.learning.schemas.flashcard_schemas import FlashcardSuggestionItem


class CreateAIChatSessionResponse(BaseModel):
    ai_chat_session_id: int
    message: str


class CreateQuestionDiscussionResponse(BaseModel):
    """A question discussion's AI Chat Session, with the question and answer it was seeded with."""

    ai_chat_session_id: int
    question: str
    user_answer: str


class SendChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1)


class AIChatSessionFlashcardSuggestionItem(FlashcardSuggestionItem):
    """A Flashcard Suggestion made in an AI Chat Session."""

    highlight_id: int | None = Field(
        ...,
        description="The highlight in the chapter the suggestion was made from; "
        "null when it was made from none",
    )


class AIChatSessionNoteSuggestionItem(BaseModel):
    """A Note Suggestion made in an AI Chat Session."""

    title: str
    body: str = Field(..., description="Markdown body, never blank")
    kind: NoteSuggestionKind
    highlight_ids: list[int] = Field(
        ..., description="The highlights in the chapter the note builds on, each once"
    )


class SendChatMessageResponse(BaseModel):
    """The assistant's reply, with the flashcards and notes it suggested when the user asked."""

    message: str
    flashcard_suggestions: list[AIChatSessionFlashcardSuggestionItem] = Field(
        ..., description="Not stored; empty unless the message asked for flashcards"
    )
    note_suggestions: list[AIChatSessionNoteSuggestionItem] = Field(
        ..., description="Not stored; empty unless the message asked for a note"
    )
