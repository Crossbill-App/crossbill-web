"""Use case for reading a chapter's text out of its book's EPUB."""

import structlog

from src.application.reading.services.chapter_content_reader import ChapterContentReader
from src.domain.common.value_objects.ids import ChapterId, UserId

logger = structlog.get_logger(__name__)


class ChapterContentUseCase:
    """Reads a chapter's text out of its book's EPUB."""

    def __init__(
        self,
        chapter_content_reader: ChapterContentReader,
    ) -> None:
        self.chapter_content_reader = chapter_content_reader

    async def get_chapter_content(self, chapter_id: int, user_id: int) -> tuple[str, str, int]:
        """The text of a chapter.

        Args:
            chapter_id: ID of the chapter
            user_id: ID of the authenticated user

        Returns:
            Tuple of (content, chapter_name, book_id)

        Raises:
            What ``ChapterContentReader.read`` raises.
        """
        chapter_id_vo = ChapterId(chapter_id)
        user_id_vo = UserId(user_id)

        chapter_content = await self.chapter_content_reader.read(chapter_id_vo, user_id_vo)
        chapter, content = chapter_content.chapter, chapter_content.text

        logger.info(
            "chapter_content_extracted",
            chapter_id=chapter_id,
            content_length=len(content),
        )

        return content, chapter.name, chapter.book_id.value
