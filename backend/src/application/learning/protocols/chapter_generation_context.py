"""Port for what the reader has already made of a chapter, used to generate its flashcards."""

from dataclasses import dataclass
from typing import Protocol

from src.domain.common.value_objects.ids import ChapterId, UserId


@dataclass(frozen=True)
class DigestAnswer:
    """A digest question with the reader's own answer to it."""

    question: str
    user_answer: str


@dataclass(frozen=True)
class ChapterGenerationContext:
    """The chapter's highlights in reading order, gist, digest answers and flashcard questions."""

    highlights: tuple[str, ...]
    gist: str | None
    digest_answers: tuple[DigestAnswer, ...]
    flashcard_questions: tuple[str, ...]


@dataclass(frozen=True)
class ChapterGenerationInput:
    text: str
    context: ChapterGenerationContext


class ChapterGenerationContextProtocol(Protocol):
    async def find(self, chapter_id: ChapterId, user_id: UserId) -> ChapterGenerationContext: ...
