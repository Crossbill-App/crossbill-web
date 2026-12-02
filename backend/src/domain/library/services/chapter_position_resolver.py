"""Which chapter of a book a place in it falls in.

The web reader has to attribute a highlight made in the browser to a chapter and
has no chapter number to attribute it by: the e-reader sends one with every
highlight it syncs, and a browser selection carries nothing but a place in the book.
"""

from collections.abc import Iterable

from src.domain.common.value_objects.character_offset import CharacterOffset
from src.domain.library.entities.chapter import Chapter


class ChapterPositionResolver:
    """Places a Character Offset among a book's chapter ranges."""

    def chapter_at(self, chapters: Iterable[Chapter], offset: CharacterOffset) -> Chapter | None:
        """The chapter whose own text holds ``offset``, or ``None`` if none does.

        Chapters' ranges partition the book, so at most one holds it. A chapter
        without offsets holds nothing, and neither does any text before the first
        chapter starts.
        """
        return next(
            (
                chapter
                for chapter in chapters
                if chapter.offsets is not None and chapter.offsets.contains(offset)
            ),
            None,
        )
