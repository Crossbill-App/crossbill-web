"""Mapper for ChapterDigest ORM ↔ Domain conversion."""

from src.domain.common.value_objects.ids import ChapterDigestId, ChapterId, DigestQuestionId
from src.domain.reading.entities.chapter_digest import (
    ChapterDigest,
    DigestQuestion,
)
from src.infrastructure.common.mappers import orm_id
from src.infrastructure.reading.orm.chapter_digest_model import (
    ChapterDigest as ChapterDigestORM,
)
from src.infrastructure.reading.orm.chapter_digest_model import (
    ChapterDigestQuestion as ChapterDigestQuestionORM,
)


class ChapterDigestMapper:
    """Mapper between ChapterDigest domain entity and ORM model."""

    def to_domain(self, orm: ChapterDigestORM) -> ChapterDigest:
        """Convert ORM model to domain entity."""
        return ChapterDigest.create_with_id(
            id=ChapterDigestId(orm.id),
            chapter_id=ChapterId(orm.chapter_id),
            questions=[
                DigestQuestion(
                    id=DigestQuestionId(q.id),
                    question=q.question,
                    answer=q.answer,
                    user_answer=q.user_answer,
                    created_at=q.created_at,
                    answered_at=q.answered_at,
                )
                for q in orm.questions
            ],
            summary=orm.summary,
            keypoints=orm.keypoints,
            generated_at=orm.generated_at,
            ai_model=orm.ai_model,
        )

    def to_orm(
        self, entity: ChapterDigest, orm: ChapterDigestORM | None = None
    ) -> ChapterDigestORM:
        """Convert domain entity to ORM model."""
        if orm is None:
            orm = ChapterDigestORM(
                id=orm_id(entity.id),
            )
        orm.chapter_id = entity.chapter_id.value
        orm.summary = entity.summary
        orm.keypoints = entity.keypoints
        rows = {row.id: row for row in orm.questions}
        orm.questions = [
            self._question_row(rows.get(q.id.value), position, q)
            for position, q in enumerate(entity.questions)
        ]
        orm.generated_at = entity.generated_at
        orm.ai_model = entity.ai_model
        return orm

    def _question_row(
        self, row: ChapterDigestQuestionORM | None, position: int, question: DigestQuestion
    ) -> ChapterDigestQuestionORM:
        """The question's row, updated in place when it has one, so its id stays."""
        if row is None:
            row = ChapterDigestQuestionORM()
        row.position = position
        row.question = question.question
        row.answer = question.answer
        row.user_answer = question.user_answer
        if question.created_at is not None:
            row.created_at = question.created_at
        row.answered_at = question.answered_at
        return row
