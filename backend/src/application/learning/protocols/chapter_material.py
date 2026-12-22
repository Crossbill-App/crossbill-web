"""Port for what the user has made of a chapter, as the assistant of an AI Chat Session reads it."""

from dataclasses import dataclass
from typing import Protocol

from src.domain.common.value_objects.ids import ChapterId, HighlightId, UserId
from src.domain.notes.entities.note import NoteKind


@dataclass(frozen=True)
class MaterialHighlight:
    id: HighlightId
    passage: str
    highlight_note: str | None


@dataclass(frozen=True)
class MaterialNote:
    title: str
    kind: NoteKind | None
    body: str


@dataclass(frozen=True)
class ChapterMaterial:
    """Highlights in reading order; notes and flashcard questions latest first."""

    highlights: tuple[MaterialHighlight, ...]
    notes: tuple[MaterialNote, ...]
    flashcard_questions: tuple[str, ...]


class ChapterMaterialProtocol(Protocol):
    async def find(self, chapter_id: ChapterId, user_id: UserId) -> ChapterMaterial: ...

    async def find_highlight_ids(
        self, chapter_id: ChapterId, user_id: UserId
    ) -> frozenset[HighlightId]: ...
