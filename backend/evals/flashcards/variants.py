"""The instructions under comparison, by name. ``baseline`` is what production runs."""

from dataclasses import dataclass

from src.infrastructure.ai.ai_agents import (
    CHAPTER_FLASHCARD_INSTRUCTIONS,
    CHAPTER_IDEA_TASK,
    CHAPTER_TERM_TASK,
)

BASELINE = "baseline"


@dataclass(frozen=True)
class Task:
    """One request of a conversation about a chapter, and the kind of card it asks for."""

    kind: str
    text: str


@dataclass(frozen=True)
class Variant:
    instructions: str
    # One request per task, in one conversation: the first follows the chapter
    # message, each later one follows the flashcards before it.
    tasks: tuple[Task, ...]


VARIANTS: dict[str, Variant] = {
    BASELINE: Variant(
        CHAPTER_FLASHCARD_INSTRUCTIONS,
        tasks=(Task("term", CHAPTER_TERM_TASK), Task("idea", CHAPTER_IDEA_TASK)),
    ),
}
