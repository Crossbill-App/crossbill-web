"""Reads a chapter's highlights, notes and flashcard questions across modules."""

from sqlalchemy import ColumnElement, and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.learning.protocols.chapter_material import (
    ChapterMaterial,
    MaterialHighlight,
    MaterialNote,
)
from src.domain.common.value_objects.ids import ChapterId, HighlightId, UserId
from src.domain.notes.entities.note import NoteKind
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.notes.orm.associations import note_chapters
from src.infrastructure.notes.orm.note_model import Note as NoteORM
from src.infrastructure.reading.highlight_order import BOOK_ORDER
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM


async def highlights_in_chapter(
    db: AsyncSession, chapter_id: ChapterId, user_id: UserId
) -> tuple[MaterialHighlight, ...]:
    """The chapter's highlights that are not deleted, in reading order."""
    rows = await db.execute(
        select(HighlightORM.id, HighlightORM.text, HighlightORM.highlight_note)
        .where(
            HighlightORM.chapter_id == chapter_id.value,
            HighlightORM.user_id == user_id.value,
            HighlightORM.deleted_at.is_(None),
        )
        .order_by(*BOOK_ORDER)
    )
    return tuple(
        MaterialHighlight(id=HighlightId(id_), passage=text, highlight_note=highlight_note)
        for id_, text, highlight_note in rows
    )


def note_in_chapter(chapter_id: ChapterId, user_id: UserId) -> ColumnElement[bool]:
    linked_note_ids = select(note_chapters.c.note_id).where(
        note_chapters.c.chapter_id == chapter_id.value
    )
    return and_(NoteORM.user_id == user_id.value, NoteORM.id.in_(linked_note_ids))


async def flashcard_questions_in_chapter(
    db: AsyncSession, chapter_id: ChapterId, user_id: UserId
) -> tuple[str, ...]:
    """The questions of the chapter's own flashcards and its highlights', oldest first.

    A flashcard made from a note belongs to no chapter.
    """
    chapter_highlight_ids = select(HighlightORM.id).where(
        HighlightORM.chapter_id == chapter_id.value
    )
    questions = await db.scalars(
        select(FlashcardORM.question)
        .where(
            FlashcardORM.user_id == user_id.value,
            or_(
                FlashcardORM.chapter_id == chapter_id.value,
                FlashcardORM.highlight_id.in_(chapter_highlight_ids),
            ),
        )
        .order_by(FlashcardORM.id)
    )
    return tuple(questions)


class SqlChapterMaterial:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def find(self, chapter_id: ChapterId, user_id: UserId) -> ChapterMaterial:
        questions = await flashcard_questions_in_chapter(self.db, chapter_id, user_id)
        return ChapterMaterial(
            highlights=await highlights_in_chapter(self.db, chapter_id, user_id),
            notes=await self._notes(chapter_id, user_id),
            flashcard_questions=questions[::-1],
        )

    async def find_highlight_ids(
        self, chapter_id: ChapterId, user_id: UserId
    ) -> frozenset[HighlightId]:
        highlights = await highlights_in_chapter(self.db, chapter_id, user_id)
        return frozenset(highlight.id for highlight in highlights)

    async def _notes(self, chapter_id: ChapterId, user_id: UserId) -> tuple[MaterialNote, ...]:
        rows = await self.db.execute(
            select(NoteORM.title, NoteORM.kind, NoteORM.body)
            .where(note_in_chapter(chapter_id, user_id))
            .order_by(NoteORM.updated_at.desc(), NoteORM.id.desc())
        )
        return tuple(
            MaterialNote(title=title, kind=NoteKind(kind) if kind else None, body=body)
            for title, kind, body in rows
        )
