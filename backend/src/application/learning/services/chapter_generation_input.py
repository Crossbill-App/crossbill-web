"""Builds what the model gets to generate a chapter's flashcards from."""

from dataclasses import replace

from src.application.learning.protocols.chapter_generation_context import (
    ChapterGenerationContextProtocol,
    ChapterGenerationInput,
)
from src.application.reading.services.chapter_content_reader import ChapterContentReader
from src.domain.common.value_objects.ids import ChapterId, UserId

MAX_GENERATION_HIGHLIGHTS = 30


class ChapterGenerationInputBuilder:
    def __init__(
        self,
        chapter_content_reader: ChapterContentReader,
        generation_context: ChapterGenerationContextProtocol,
    ) -> None:
        self.chapter_content_reader = chapter_content_reader
        self.generation_context = generation_context

    async def build(self, chapter_id: ChapterId, user_id: UserId) -> ChapterGenerationInput:
        text = (await self.chapter_content_reader.read(chapter_id, user_id)).text
        context = await self.generation_context.find(chapter_id, user_id)
        return ChapterGenerationInput(
            text=text,
            context=replace(context, highlights=context.highlights[:MAX_GENERATION_HIGHLIGHTS]),
        )
