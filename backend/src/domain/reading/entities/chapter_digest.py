from dataclasses import dataclass, field, replace
from datetime import datetime

from src.domain.common.entity import Entity
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects.ids import ChapterDigestId, ChapterId, DigestQuestionId
from src.domain.reading.exceptions import (
    DigestQuestionNotFoundError,
    DigestQuestionUnansweredError,
)


def _is_blank(answer: str) -> bool:
    return not answer.strip()


@dataclass(frozen=True)
class DigestQuestion:
    """A digest's comprehension question, its AI answer and the user's answer.

    ``created_at`` is when it was generated, and ``answered_at`` when the user last
    changed their answer; it is ``None`` while the question is unanswered, and for
    answers saved before Crossbill recorded the time.
    """

    question: str
    answer: str
    user_answer: str = ""
    id: DigestQuestionId = field(default_factory=DigestQuestionId.generate)
    created_at: datetime | None = None
    answered_at: datetime | None = None

    @property
    def is_answered(self) -> bool:
        return not _is_blank(self.user_answer)

    def answered(self) -> "AnsweredDigestQuestion":
        """This question with the user's answer, raising ``DigestQuestionUnansweredError`` if blank."""
        return AnsweredDigestQuestion(
            id=self.id, question=self.question, answer=self.answer, user_answer=self.user_answer
        )

    def with_user_answer(self, user_answer: str, answered_at: datetime) -> "DigestQuestion":
        """This question answered with ``user_answer``, dated if the answer changed."""
        if _is_blank(user_answer):
            return replace(self, user_answer=user_answer, answered_at=None)
        if user_answer == self.user_answer:
            return self
        return replace(self, user_answer=user_answer, answered_at=answered_at)


@dataclass(frozen=True)
class AnsweredDigestQuestion:
    """A digest question the user has answered: its ``user_answer`` is not blank."""

    id: DigestQuestionId
    question: str
    answer: str
    user_answer: str

    def __post_init__(self) -> None:
        if _is_blank(self.user_answer):
            raise DigestQuestionUnansweredError(self.id.value)


@dataclass
class ChapterDigest(Entity[ChapterDigestId]):
    """
    Chapter digest entity.

    Contains AI-generated summary and keypoints to help readers
    understand what to expect before reading a chapter.
    """

    # Identity
    id: ChapterDigestId
    chapter_id: ChapterId

    # Content
    summary: str
    keypoints: list[str]
    questions: list[DigestQuestion]

    # Metadata
    generated_at: datetime
    ai_model: str

    def __post_init__(self) -> None:
        """Validate invariants."""
        if not self.summary or not self.summary.strip():
            raise DomainError("Summary cannot be empty")

        if not self.keypoints:
            raise DomainError("Keypoints list cannot be empty")

        if any(not kp or not kp.strip() for kp in self.keypoints):
            raise DomainError("Keypoints cannot contain empty strings")

        if not self.ai_model or not self.ai_model.strip():
            raise DomainError("AI model cannot be empty")

    def question(self, question_id: DigestQuestionId) -> DigestQuestion:
        """The question with ``question_id``, raising ``DigestQuestionNotFoundError`` if absent."""
        for question in self.questions:
            if question.id == question_id:
                return question
        raise DigestQuestionNotFoundError(question_id.value)

    def update_user_answers(
        self, answers: dict[DigestQuestionId, str], answered_at: datetime
    ) -> None:
        """Update user answers by question id. Mutates in place.

        Raises:
            DigestQuestionNotFoundError: If the digest has no question with one of the ids;
                then no answer is updated.
        """
        unknown = answers.keys() - {q.id for q in self.questions}
        if unknown:
            raise DigestQuestionNotFoundError(min(question_id.value for question_id in unknown))
        self.questions = [
            q.with_user_answer(answers[q.id], answered_at) if q.id in answers else q
            for q in self.questions
        ]

    def regenerate(self, generated: "ChapterDigest") -> None:
        """Take a newly generated digest's content, keeping every question the user answered.

        The answered questions come first, in their order; the generated questions follow,
        less any the user has already answered.
        """
        answered = [q for q in self.questions if q.is_answered]
        answered_texts = {q.question for q in answered}
        self.summary = generated.summary
        self.keypoints = generated.keypoints
        self.questions = answered + [
            q for q in generated.questions if q.question not in answered_texts
        ]
        self.generated_at = generated.generated_at
        self.ai_model = generated.ai_model

    # Factory methods
    @classmethod
    def create(
        cls,
        *,
        chapter_id: ChapterId,
        summary: str,
        keypoints: list[str],
        questions: list[DigestQuestion],
        generated_at: datetime,
        ai_model: str,
    ) -> "ChapterDigest":
        """Factory for creating a new digest."""
        return cls(
            id=ChapterDigestId.generate(),
            chapter_id=chapter_id,
            summary=summary.strip(),
            keypoints=[kp.strip() for kp in keypoints],
            questions=[replace(q, created_at=generated_at) for q in questions],
            generated_at=generated_at,
            ai_model=ai_model.strip(),
        )

    @classmethod
    def create_with_id(
        cls,
        *,
        id: ChapterDigestId,
        chapter_id: ChapterId,
        summary: str,
        keypoints: list[str],
        questions: list[DigestQuestion],
        generated_at: datetime,
        ai_model: str,
    ) -> "ChapterDigest":
        """Factory for reconstituting from persistence."""
        return cls(
            id=id,
            chapter_id=chapter_id,
            summary=summary,
            keypoints=keypoints,
            questions=questions,
            generated_at=generated_at,
            ai_model=ai_model,
        )
