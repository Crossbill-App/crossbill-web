"""Reads a chapter's highlights, gist, digest answers and flashcard questions across modules."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.learning.protocols.chapter_generation_context import (
    ChapterGenerationContext,
    DigestAnswer,
)
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.notes.entities.note import NoteKind
from src.infrastructure.learning.generation.sql_chapter_material import (
    flashcard_questions_in_chapter,
    highlights_in_chapter,
    note_in_chapter,
)
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.notes.orm.note_model import Note as NoteORM
from src.infrastructure.reading.orm.chapter_digest_model import ChapterDigest as ChapterDigestORM
from src.infrastructure.reading.orm.chapter_digest_model import (
    ChapterDigestQuestion as ChapterDigestQuestionORM,
)


class SqlChapterGenerationContext:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def find(self, chapter_id: ChapterId, user_id: UserId) -> ChapterGenerationContext:
        highlights = await highlights_in_chapter(self.db, chapter_id, user_id)
        return ChapterGenerationContext(
            highlights=tuple(highlight.passage for highlight in highlights),
            gist=await self._gist(chapter_id, user_id),
            digest_answers=await self._digest_answers(chapter_id, user_id),
            flashcard_questions=await flashcard_questions_in_chapter(self.db, chapter_id, user_id),
        )

    async def _gist(self, chapter_id: ChapterId, user_id: UserId) -> str | None:
        body = await self.db.scalar(
            select(NoteORM.body)
            .where(note_in_chapter(chapter_id, user_id), NoteORM.kind == NoteKind.GIST.value)
            .order_by(NoteORM.updated_at.desc())
            .limit(1)
        )
        return body if body and body.strip() else None

    async def _digest_answers(
        self, chapter_id: ChapterId, user_id: UserId
    ) -> tuple[DigestAnswer, ...]:
        rows = await self.db.execute(
            select(ChapterDigestQuestionORM.question, ChapterDigestQuestionORM.user_answer)
            .join(
                ChapterDigestORM, ChapterDigestORM.id == ChapterDigestQuestionORM.chapter_digest_id
            )
            .join(ChapterORM, ChapterORM.id == ChapterDigestORM.chapter_id)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(
                ChapterDigestORM.chapter_id == chapter_id.value,
                BookORM.user_id == user_id.value,
                func.trim(ChapterDigestQuestionORM.user_answer) != "",
            )
            .order_by(ChapterDigestQuestionORM.position)
        )
        return tuple(
            DigestAnswer(question=question, user_answer=user_answer)
            for question, user_answer in rows
        )
