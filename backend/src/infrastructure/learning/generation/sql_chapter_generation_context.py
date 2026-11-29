"""Reads a chapter's highlights, gist, digest answers and card questions across modules."""

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.learning.protocols.chapter_generation_context import (
    ChapterGenerationContext,
    DigestAnswer,
)
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.common.value_objects.position import Position
from src.domain.notes.entities.note import NoteKind
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.library.orm.chapter_model import Chapter as ChapterORM
from src.infrastructure.notes.orm.associations import note_chapters
from src.infrastructure.notes.orm.note_model import Note as NoteORM
from src.infrastructure.reading.orm.chapter_digest_model import ChapterDigest as ChapterDigestORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


class SqlChapterGenerationContext:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def find(self, chapter_id: ChapterId, user_id: UserId) -> ChapterGenerationContext:
        return ChapterGenerationContext(
            highlights=await self._highlights(chapter_id.value, user_id.value),
            gist=await self._gist(chapter_id.value, user_id.value),
            digest_answers=await self._digest_answers(chapter_id.value, user_id.value),
            card_questions=await self._card_questions(chapter_id.value, user_id.value),
        )

    async def _highlights(self, chapter_id: int, user_id: int) -> tuple[str, ...]:
        rows = (
            await self.db.execute(
                select(HighlightORM.text, HighlightORM.position)
                .where(
                    HighlightORM.chapter_id == chapter_id,
                    HighlightORM.user_id == user_id,
                    HighlightORM.deleted_at.is_(None),
                )
                .order_by(HighlightORM.id)
            )
        ).all()
        return tuple(text for text, _ in sorted(rows, key=lambda row: _document_order(row[1])))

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
        questions = await self.db.scalar(
            select(ChapterDigestORM.questions)
            .join(ChapterORM, ChapterORM.id == ChapterDigestORM.chapter_id)
            .join(BookORM, BookORM.id == ChapterORM.book_id)
            .where(ChapterDigestORM.chapter_id == chapter_id, BookORM.user_id == user_id)
        )
        return tuple(
            DigestAnswer(question=q["question"], answer=q["user_answer"])
            for q in questions or []
            if q.get("user_answer", "").strip()
        )

    async def _card_questions(self, chapter_id: int, user_id: int) -> tuple[str, ...]:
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


def _document_order(position: list[int] | None) -> tuple[bool, Position]:
    if position is None:
        return (True, Position(index=0))
    return (False, Position.from_json(position))
