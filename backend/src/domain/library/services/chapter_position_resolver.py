"""Which chapter of a book a place in it falls in, for a Web Reader highlight:
unlike an E-reader sync, a browser selection names no chapter number."""

from collections.abc import Iterable

from src.domain.common.value_objects.character_offset import CharacterOffset
from src.domain.library.entities.chapter import Chapter


class ChapterPositionResolver:
    """Places a Character Offset among a book's chapter ranges."""

    def chapter_at(self, chapters: Iterable[Chapter], offset: CharacterOffset) -> Chapter | None:
        """The one chapter whose range holds ``offset``, as the ranges partition the
        book; ``None`` before the first chapter, and a chapter without offsets holds nothing."""
        return next(
            (
                chapter
                for chapter in chapters
                if chapter.offsets is not None and chapter.offsets.contains(offset)
            ),
            None,
        )
