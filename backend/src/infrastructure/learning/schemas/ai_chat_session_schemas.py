from typing import Annotated, Literal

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


class SourceBookRef(BaseModel):
    """The book a source is opened in."""

    id: int
    title: str


class _CitedSourceItem(BaseModel):
    id: str = Field(..., description="What a marker in the message names the source by, as in [s3]")
    text: str = Field(..., description="The start of the text when it is long")


class CitedHighlight(_CitedSourceItem):
    """A highlight the message cites."""

    kind: Literal["highlight"]
    highlight_id: int
    book: SourceBookRef
    chapter_name: str | None


class CitedNote(_CitedSourceItem):
    """A note the message cites."""

    kind: Literal["note"]
    note_id: int
    book: SourceBookRef | None = Field(
        ...,
        description="The AI Chat Session's book if the note is linked to it; null without any book",
    )
    title: str


class CitedDigest(_CitedSourceItem):
    """A chapter digest the message cites. It opens in the view of its chapter."""

    kind: Literal["digest"]
    chapter_id: int
    book: SourceBookRef
    chapter_name: str


class CitedBookText(_CitedSourceItem):
    """A place in the text of a book that the message cites."""

    kind: Literal["book_text"]
    book: SourceBookRef
    chapter_name: str | None
    start_xpoint: str
    end_xpoint: str
    overlaps_highlight: bool = Field(
        ..., description="Whether the user had a highlight there when the assistant searched"
    )


CitedSourceItem = Annotated[
    CitedHighlight | CitedNote | CitedDigest | CitedBookText, Field(discriminator="kind")
]


class SendChatMessageResponse(BaseModel):
    """The assistant's reply, with the flashcards and notes it suggested when the user asked."""

    message: str = Field(
        ..., description="Markdown, with a marker such as [s3] after what a source supports"
    )
    sources: list[CitedSourceItem] = Field(
        ..., description="The sources the message cites, each once, in the order of first use"
    )
    flashcard_suggestions: list[AIChatSessionFlashcardSuggestionItem] = Field(
        ..., description="Not stored; empty unless the message asked for flashcards"
    )
    note_suggestions: list[AIChatSessionNoteSuggestionItem] = Field(
        ..., description="Not stored; empty unless the message asked for a note"
    )
