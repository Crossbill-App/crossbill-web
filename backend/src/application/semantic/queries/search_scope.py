"""Which of the user's Books a search in an AI Chat Session reaches."""

from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.queries.book_list import BookListQueryProtocol
from src.domain.common.value_objects.ids import ChapterId, UserId
from src.domain.reading.exceptions import ChapterNotFoundError

#: A scope as the assistant names it; a collection holds Book ids, which may be anyone's.
NamedScope = Literal["current_book", "library"] | Collection[int]


@dataclass(frozen=True)
class SearchScope:
    """A scope whose Books are all the user's own."""

    user_id: UserId
    #: The Book the AI Chat Session is about, whether it is searched or not.
    current_book_id: int
    #: None for the whole library.
    book_ids: frozenset[int] | None


class UnknownBooksError(Exception):
    """Raised when a search is scoped to ids that are not the user's Books."""

    def __init__(self, book_ids: frozenset[int]) -> None:
        super().__init__(f"Not the user's books: {sorted(book_ids)}")
        self.book_ids = book_ids


class SearchScopeResolver:
    def __init__(self, chapters: ChapterRepositoryProtocol, books: BookListQueryProtocol) -> None:
        self.chapters = chapters
        self.books = books

    async def current_book_id(self, chapter_id: ChapterId, user_id: UserId) -> int:
        """The Book of the Chapter that the AI Chat Session is about.

        Raises:
            ChapterNotFoundError: If the user has no such Chapter
        """
        chapter = await self.chapters.find_by_id(chapter_id, user_id)
        if chapter is None:
            raise ChapterNotFoundError(chapter_id.value)
        return chapter.book_id.value

    async def resolve(
        self, scope: NamedScope, *, chapter_id: ChapterId, user_id: UserId
    ) -> SearchScope:
        """
        Raises:
            ChapterNotFoundError: If the user has no such Chapter
            UnknownBooksError: If any of the ids is not one of the user's Books
        """
        current_book_id = await self.current_book_id(chapter_id, user_id)
        match scope:
            case "library":
                book_ids = None
            case "current_book":
                book_ids = frozenset([current_book_id])
            case named:
                book_ids = await self._own_books(frozenset(named), user_id)
        return SearchScope(user_id, current_book_id, book_ids)

    async def _own_books(self, book_ids: frozenset[int], user_id: UserId) -> frozenset[int]:
        # Compared here, as the assistant can send a number too large for the database.
        if unknown := book_ids - await self.books.list_ids(user_id):
            raise UnknownBooksError(unknown)
        return book_ids
