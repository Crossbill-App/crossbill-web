"""Use case for retrieving chapter text content from EPUB files."""

import structlog

from src.application.reading.services.chapter_text_reader import ChapterTextReader
from src.domain.common.value_objects.ids import ChapterId, UserId

logger = structlog.get_logger(__name__)


class ChapterContentUseCase:
    """Use case for extracting chapter text content from EPUB files."""

    def __init__(
        self,
        chapter_text_reader: ChapterTextReader,
    ) -> None:
        self.chapter_text_reader = chapter_text_reader

    async def get_chapter_content(self, chapter_id: int, user_id: int) -> tuple[str, str, int]:
        """Extract text content for a chapter.

        Args:
            chapter_id: ID of the chapter
            user_id: ID of the authenticated user

        Returns:
            Tuple of (content, chapter_name, book_id)

        Raises:
            NotFoundError: Chapter not found
            DomainError: Chapter has no position data or EPUB not available
        """
        chapter_id_vo = ChapterId(chapter_id)
        user_id_vo = UserId(user_id)

        chapter_text = await self.chapter_text_reader.read(chapter_id_vo, user_id_vo)
        chapter, content = chapter_text.chapter, chapter_text.text

        logger.info(
            "chapter_content_extracted",
            chapter_id=chapter_id,
            content_length=len(content),
        )

        return content, chapter.name, chapter.book_id.value
