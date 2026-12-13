"""Read use case for the ereader's chapter-digest list."""

from src.application.reading.queries.ereader_digest import (
    EreaderChapterDigestView,
    EreaderDigestQueryProtocol,
)
from src.domain.common.value_objects.ids import UserId
from src.domain.reading.exceptions import BookNotFoundError


class GetEreaderBookDigestsUseCase:
    """Serve every chapter's digest for a book identified by its E-reader Book ID."""

    def __init__(self, ereader_digest_query: EreaderDigestQueryProtocol) -> None:
        self.ereader_digest_query = ereader_digest_query

    async def get_digests_for_ereader_book(
        self, ereader_book_id: str, user_id: UserId
    ) -> tuple[EreaderChapterDigestView, ...]:
        """Get ereader-friendly digest for every chapter that has it.

        Chapters come back in chapter-number order, and chapters without
        a digest are omitted.

        Raises:
            BookNotFoundError: If the user has no book with this E-reader Book ID.
        """
        items = await self.ereader_digest_query.list_for_ereader_book(ereader_book_id, user_id)
        if items is None:
            raise BookNotFoundError(ereader_book_id)
        return items
