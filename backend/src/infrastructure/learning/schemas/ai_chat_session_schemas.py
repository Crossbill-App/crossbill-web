from pydantic import BaseModel, Field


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
    message: str
