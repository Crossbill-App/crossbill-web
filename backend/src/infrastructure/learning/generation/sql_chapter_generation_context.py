"""Reads a chapter's highlights, gist, digest answers and flashcard questions across modules."""

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.learning.protocols.chapter_generation_context import (
    ChapterGenerationContext,
    DigestAnswer,
)
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.notes.entities.note import NoteKind
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.notes.orm.associations import note_chapters
from src.infrastructure.notes.orm.note_model import Note as NoteORM
from src.infrastructure.reading.highlight_order import BOOK_ORDER
from src.infrastructure.reading.orm.chapter_digest_model import ChapterDigest as ChapterDigestORM
from src.infrastructure.reading.orm.chapter_digest_model import (
    ChapterDigestQuestion as ChapterDigestQuestionORM,
)
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class SqlChapterGenerationContext:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def find(self, chapter_id: ChapterId, user_id: UserId) -> ChapterGenerationContext:
        return ChapterGenerationContext(
            highlights=await self._highlights(chapter_id.value, user_id.value),
            gist=await self._gist(chapter_id.value, user_id.value),
            digest_answers=await self._digest_answers(chapter_id.value, user_id.value),
            flashcard_questions=await self._flashcard_questions(chapter_id.value, user_id.value),
        )

    async def _highlights(self, chapter_id: int, user_id: int) -> tuple[str, ...]:
        texts = await self.db.scalars(
            select(HighlightORM.text)
            .where(
                HighlightORM.chapter_id == chapter_id,
                HighlightORM.user_id == user_id,
                HighlightORM.deleted_at.is_(None),
            )
            .order_by(*BOOK_ORDER)
        )
        return tuple(texts)

    async def _gist(self, chapter_id: int, user_id: int) -> str | None:
        body = await self.db.scalar(
            select(NoteORM.body)
            .join(note_chapters, note_chapters.c.note_id == NoteORM.id)
            .where(
                note_chapters.c.chapter_id == chapter_id,
                NoteORM.user_id == user_id,
                NoteORM.kind == NoteKind.GIST.value,
            )
            .order_by(NoteORM.updated_at.desc())
            .limit(1)
        )
        return body if body and body.strip() else None

    async def _digest_answers(self, chapter_id: int, user_id: int) -> tuple[DigestAnswer, ...]:
        rows = await self.db.execute(
            select(ChapterDigestQuestionORM.question, ChapterDigestQuestionORM.user_answer)
            .join(
                ChapterDigestORM, ChapterDigestORM.id == ChapterDigestQuestionORM.chapter_digest_id
            )
            .join(ChapterORM, ChapterORM.id == ChapterDigestORM.chapter_id)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(
                ChapterDigestORM.chapter_id == chapter_id,
                BookORM.user_id == user_id,
                func.trim(ChapterDigestQuestionORM.user_answer) != "",
            )
            .order_by(ChapterDigestQuestionORM.position)
        )
        return tuple(
            DigestAnswer(question=question, user_answer=user_answer)
            for question, user_answer in rows
        )

    async def _flashcard_questions(self, chapter_id: int, user_id: int) -> tuple[str, ...]:
        chapter_highlight_ids = select(HighlightORM.id).where(HighlightORM.chapter_id == chapter_id)
        questions = await self.db.scalars(
            select(FlashcardORM.question)
            .where(
                FlashcardORM.user_id == user_id,
                or_(
                    FlashcardORM.chapter_id == chapter_id,
                    FlashcardORM.highlight_id.in_(chapter_highlight_ids),
                ),
            )
            .order_by(FlashcardORM.id)
        )
        return tuple(questions)
