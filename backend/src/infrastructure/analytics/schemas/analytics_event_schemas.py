"""Pydantic schemas for Analytics Events."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from src.domain.analytics.entities.analytics_event import FormFactor
from src.domain.learning.entities.ai_chat_session import AIChatSessionKind

LARGEST_VIEWPORT_SIDE = 100_000


class PageViewed(BaseModel):
    """A page of the web app was shown: once per route change, including the first load."""

    model_config = ConfigDict(extra="forbid")

    name: Literal["page_viewed"]
    route: str = Field(
        ...,
        pattern=r"^/",
        max_length=200,
        description="The matched route's template, such as /book/$bookId/flashcards",
    )
    book_id: int | None = Field(None, gt=0, description="The Book the route shows, if any")


class _FeatureEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")


class _ChapterEvent(_FeatureEvent):
    book_id: int = Field(..., gt=0, description="The Book the Chapter is in")
    chapter_id: int = Field(..., gt=0)


class ChapterDigestOpened(_ChapterEvent):
    """The Chapter Digest of one Chapter was shown."""

    name: Literal["chapter_digest_opened"]


class ChapterDigestQuestionAnswered(_ChapterEvent):
    """An answer to one of a Chapter Digest's questions was saved."""

    name: Literal["chapter_digest_question_answered"]


class AIChatSessionOpened(_ChapterEvent):
    """The screen of an AI Chat Session about a Chapter was opened."""

    name: Literal["ai_chat_session_opened"]
    kind: AIChatSessionKind


class GistEditorOpened(_ChapterEvent):
    """The inline editor of a Chapter's gist Note was opened."""

    name: Literal["gist_editor_opened"]


class NoteEditorOpened(_FeatureEvent):
    """The Note editor was opened, on a new Note or an existing one."""

    name: Literal["note_editor_opened"]
    book_id: int = Field(..., gt=0)
    note: Literal["new", "existing"] = Field(..., description="Whether the Note is new")


class _ReviewEvent(_FeatureEvent):
    opened_from: Literal["flashcards_page", "landing_page"] = Field(
        ...,
        description="Where the Review was opened: a Book's flashcards page, or the landing page",
    )
    book_id: int | None = Field(
        ...,
        gt=0,
        description="The Book whose Due Flashcards are reviewed; null for every Book's",
    )

    @model_validator(mode="after")
    def _reviews_one_book_from_its_flashcards_page_only(self) -> Self:
        if (self.opened_from == "flashcards_page") != (self.book_id is not None):
            raise ValueError(
                "A Review has a Book when opened on its flashcards page, and only then"
            )
        return self


class ReviewOpened(_ReviewEvent):
    """A Review of Due Flashcards was opened."""

    name: Literal["review_opened"]


class ReviewFinished(_ReviewEvent):
    """A Review showed its finished screen: no Due Flashcard was left in it."""

    name: Literal["review_finished"]


# Each member is discriminated by its name. Its book_id and chapter_id fields
# fill the Book and Chapter columns; its other fields are the payload.
AnalyticsEventSchema = Annotated[
    PageViewed
    | ChapterDigestOpened
    | ChapterDigestQuestionAnswered
    | AIChatSessionOpened
    | NoteEditorOpened
    | GistEditorOpened
    | ReviewOpened
    | ReviewFinished,
    Field(discriminator="name"),
]


class Viewport(BaseModel):
    """The size of the web app's window, in CSS pixels."""

    model_config = ConfigDict(extra="forbid")

    width: int = Field(..., gt=0, le=LARGEST_VIEWPORT_SIDE)
    height: int = Field(..., gt=0, le=LARGEST_VIEWPORT_SIDE)


class AnalyticsEventRequest(BaseModel):
    """An Analytics Event and the screen the web app was shown on."""

    model_config = ConfigDict(extra="forbid")

    event: AnalyticsEventSchema
    form_factor: FormFactor = Field(..., description="The kind of screen, by the window's width")
    viewport: Viewport
