"""Builds what the model gets to generate a chapter's flashcards from."""

from dataclasses import dataclass

from src.application.learning.protocols.chapter_generation_context import (
    ChapterGenerationContext,
    ChapterGenerationContextProtocol,
)
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.reading.services.chapter_text_reader import ChapterTextReader
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.reading.exceptions import ChapterNotFoundError

MAX_GENERATION_HIGHLIGHTS = 30


@dataclass(frozen=True)
class ChapterGenerationInput:
    chapter_id: ChapterId
    text: str
    context: ChapterGenerationContext


class ChapterGenerationInputBuilder:
    def __init__(
        self,
        chapter_repo: ChapterRepositoryProtocol,
        chapter_text_reader: ChapterTextReader,
        generation_context: ChapterGenerationContextProtocol,
    ) -> None:
        self.chapter_repo = chapter_repo
        self.chapter_text_reader = chapter_text_reader
        self.generation_context = generation_context

    async def build(self, chapter_id: ChapterId, user_id: UserId) -> ChapterGenerationInput:
        chapter = await self.chapter_repo.find_by_id(chapter_id, user_id)
        if not chapter:
            raise ChapterNotFoundError(chapter_id.value)

        text = await self.chapter_text_reader.read(chapter, user_id)
        context = await self.generation_context.find(chapter_id, user_id)
        return ChapterGenerationInput(
            chapter_id=chapter_id,
            text=text,
            context=ChapterGenerationContext(
                highlights=context.highlights[:MAX_GENERATION_HIGHLIGHTS],
                gist=context.gist,
                digest_answers=context.digest_answers,
                card_questions=context.card_questions,
            ),
        )
