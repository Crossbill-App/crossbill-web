"""Star a chapter, or take its Star away."""

import structlog

from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.reading.exceptions import ChapterNotFoundError

logger = structlog.get_logger(__name__)


class StarChapterUseCase:
    """Set whether one chapter is starred; its sub-chapters and highlights keep their own Stars."""

    def __init__(self, chapter_repository: ChapterRepositoryProtocol) -> None:
        self.chapter_repository = chapter_repository

    async def set_starred(self, chapter_id: int, user_id: int, *, starred: bool) -> None:
        """Star or unstar the chapter; one already so stays as it is.

        Raises:
            ChapterNotFoundError: If the user has no such chapter.
        """
        chapter = await self.chapter_repository.find_by_id(ChapterId(chapter_id), UserId(user_id))
        if chapter is None:
            raise ChapterNotFoundError(chapter_id)

        chapter.set_starred(starred)
        await self.chapter_repository.save_star(chapter)

        logger.info("chapter_star_set", chapter_id=chapter_id, starred=starred)
