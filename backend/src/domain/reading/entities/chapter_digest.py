from dataclasses import dataclass
from datetime import datetime

from src.domain.common.entity import Entity
from src.domain.common.exceptions import DomainError
from src.domain.common.value_objects.ids import ChapterDigestId, ChapterId


@dataclass(frozen=True)
class DigestQuestion:
    question: str
    answer: str
    user_answer: str = ""

    @property
    def is_answered(self) -> bool:
        return bool(self.user_answer.strip())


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

    def update_user_answers(self, answers: dict[int, str]) -> None:
        """Update user answers by question index. Mutates in place."""
        for index, answer_text in answers.items():
            if 0 <= index < len(self.questions):
                old_q = self.questions[index]
                self.questions[index] = DigestQuestion(
                    question=old_q.question,
                    answer=old_q.answer,
                    user_answer=answer_text,
                )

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
            questions=questions,
            generated_at=generated_at,
            ai_model=ai_model.strip(),
        )

    @classmethod
    def create_with_id(
        cls,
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
