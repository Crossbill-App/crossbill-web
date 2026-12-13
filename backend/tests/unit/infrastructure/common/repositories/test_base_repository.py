"""What a delete through ``BaseRepository`` costs and whom it spares.

That the row and its links are gone is covered through the endpoints; these pin
the statement count, which no endpoint can observe, and the ownership scope of
a bookmark, which is reached through its highlight.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects.ids import BookmarkId, FlashcardId, UserId
from src.infrastructure.learning.repositories.flashcard_repository import FlashcardRepository
from src.infrastructure.reading.repositories.bookmark_repository import BookmarkRepository
from tests.conftest import OTHER_USER_ID, create_bookmark, recorded_statements


async def test_deleting_a_loaded_row_takes_one_statement(
    db_session: AsyncSession, test_flashcard: models.Flashcard, test_user: models.User
) -> None:
    flashcards = FlashcardRepository(db_session)
    flashcard_id, owner = FlashcardId(test_flashcard.id), UserId(test_user.id)
    assert await flashcards.find_by_id(flashcard_id, owner) is not None

    with recorded_statements(db_session) as statements:
        deleted = await flashcards.delete(flashcard_id, owner)

    assert deleted is True
    assert [statement.split()[0] for statement in statements] == ["DELETE"]
    assert test_flashcard not in db_session
    assert await flashcards.find_by_id(flashcard_id, owner) is None


async def test_a_bookmark_is_deleted_only_by_its_highlights_owner(
    db_session: AsyncSession, test_highlight: models.Highlight, test_user: models.User
) -> None:
    bookmark = await create_bookmark(db_session, test_highlight)
    bookmarks = BookmarkRepository(db_session)
    bookmark_id = BookmarkId(bookmark.id)

    by_stranger = await bookmarks.delete(bookmark_id, UserId(OTHER_USER_ID))
    by_owner = await bookmarks.delete(bookmark_id, UserId(test_user.id))

    assert (by_stranger, by_owner) == (False, True)
    assert await db_session.get(models.Bookmark, bookmark.id, populate_existing=True) is None
