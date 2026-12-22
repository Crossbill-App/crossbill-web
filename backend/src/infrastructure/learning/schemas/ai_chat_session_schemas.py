from pydantic import BaseModel, Field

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


class SendChatMessageResponse(BaseModel):
    """The assistant's reply, with the flashcards it suggested because the user asked for them."""

    message: str
    flashcard_suggestions: list[FlashcardSuggestionItem] = Field(
        ..., description="Not stored; empty unless the message asked for flashcards"
    )
