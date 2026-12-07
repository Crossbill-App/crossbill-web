"""What a delete through ``BaseRepository`` costs and whom it spares.

That the row and its links are gone is covered through the endpoints; these pin
the statement count, which no endpoint can observe, and the ownership scope of
a bookmark, which is reached through its highlight.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src import models
from src.domain.common.value_objects.ids import BookmarkId, TagId, UserId
from src.infrastructure.reading.repositories.bookmark_repository import BookmarkRepository
from src.infrastructure.tagging.repositories.tag_repository import TagRepository
from tests.conftest import OTHER_USER_ID, create_bookmark, recorded_statements


async def test_deleting_a_loaded_row_takes_one_statement(
    db_session: AsyncSession, test_tag: models.Tag, test_user: models.User
) -> None:
    tags = TagRepository(db_session)
    tag_id, owner = TagId(test_tag.id), UserId(test_user.id)
    assert await tags.find_by_id(tag_id, owner) is not None

    with recorded_statements(db_session) as statements:
        deleted = await tags.delete(tag_id, owner)

    assert deleted is True
    assert [statement.split()[0] for statement in statements] == ["DELETE"]
    assert test_tag not in db_session
    assert await tags.find_by_id(tag_id, owner) is None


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
