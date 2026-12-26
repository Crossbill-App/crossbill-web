"""ORM-to-DTO mapping for the view DTOs shared across read models.

Nothing here decides anything: a highlight's effective label arrives already
resolved from the caller's ``LabelResolutionService``, so the rule stays where
the domain put it (ADR-0001, rule 1).
"""

from collections.abc import Mapping

from sqlalchemy.orm import joinedload, noload
from sqlalchemy.orm.interfaces import LoaderOption

from src.application.common.queries.highlight_row import HighlightLabelView, HighlightRow
from src.application.common.queries.refs import FlashcardRef, TagRef
from src.domain.common.time import as_aware
from src.domain.learning.value_objects.flashcard_origin import FlashcardOrigin
from src.domain.learning.value_objects.flashcard_status import FlashcardStatus
from src.domain.reading.value_objects.highlight_label import color_code_for
from src.infrastructure.learning.orm.flashcard_model import Flashcard as FlashcardORM
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.tagging.orm.tag_model import Tag as TagORM


def label_view(color: str, labels: Mapping[str, str]) -> HighlightLabelView:
    """What a highlight drawn in ``color`` shows, given its book's effective labels by colour."""
    return HighlightLabelView(color=color, text=labels.get(color), color_code=color_code_for(color))


def tag_ref(row: TagORM) -> TagRef:
    """Map a tag row to its view DTO."""
    return TagRef(id=row.id, name=row.name, tag_group_id=row.tag_group_id)


def flashcard_ref(row: FlashcardORM) -> FlashcardRef:
    """Map a flashcard row to its view DTO."""
    return FlashcardRef(
        id=row.id,
        user_id=row.user_id,
        book_id=row.book_id,
        highlight_id=row.highlight_id,
        chapter_id=row.chapter_id,
        note_id=row.note_id,
        question=row.question,
        answer=row.answer,
        status=FlashcardStatus(row.status),
        origin=FlashcardOrigin(row.origin),
        due=as_aware(row.due) if row.due else None,
        last_review=as_aware(row.last_review) if row.last_review else None,
    )


def highlight_row_relations() -> tuple[LoaderOption, ...]:
    """The relations ``highlight_row`` reads besides the chapter, which each view loads its own way.

    Built per query: a loader option made at import would configure the ORM before every
    model is registered. Highlight.reading_sessions is lazy="selectin" and no view renders it.
    """
    return (
        joinedload(HighlightORM.tags),
        joinedload(HighlightORM.flashcards),
        noload(HighlightORM.reading_sessions),
    )


def highlight_row(row: HighlightORM, labels: Mapping[str, str]) -> HighlightRow:
    """Map a highlight row and its eagerly loaded relations to the view DTO."""
    return HighlightRow(
        id=row.id,
        book_id=row.book_id,
        chapter_id=row.chapter_id,
        chapter_name=row.chapter.name if row.chapter else None,
        chapter_number=row.chapter.chapter_number if row.chapter else None,
        text=row.text,
        datetime=row.datetime,
        label=label_view(row.color, labels),
        withheld=row.withheld_at is not None,
        starred=row.starred_at is not None,
        tags=tuple(tag_ref(tag) for tag in row.tags),
        flashcards=tuple(flashcard_ref(flashcard) for flashcard in row.flashcards),
        created_at=row.created_at,
        updated_at=row.updated_at,
    )
