"""That the tag store's writes wait for their caller's commit.

What each write stores is covered through the endpoints, where every request
commits; only here can a write be seen to leave the commit to its caller.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.common.value_objects.ids import BookId, TagGroupId, TagId, UserId
from src.domain.tagging.entities.tag import Tag
from src.domain.tagging.entities.tag_group import TagGroup
from src.infrastructure.tagging.repositories.tag_store import TagStore
from src.models import Book
from src.models import Tag as TagORM
from src.models import TagGroup as TagGroupORM

READER = UserId(1)


async def test_the_store_leaves_every_write_for_its_caller_to_commit(
    db_session: AsyncSession, test_book: Book, test_tag: TagORM, test_tag_group: TagGroupORM
) -> None:
    store = TagStore(db_session)
    book_id = BookId(test_book.id)
    renamed_tag = await store.find_by_id(TagId(test_tag.id), READER)
    renamed_group = await store.find_group_by_id(TagGroupId(test_tag_group.id), book_id)
    assert renamed_tag is not None
    assert renamed_group is not None

    await store.insert(Tag.create(user_id=READER, book_id=book_id, name="New"))
    await store.insert_group(TagGroup.create(book_id=book_id, name="New"))
    renamed_tag.rename("Renamed")
    await store.update(renamed_tag)
    renamed_group.rename("Renamed")
    await store.update_group(renamed_group)
    assert await store.delete_in_book(TagId(test_tag.id), book_id, READER)
    assert await store.delete_group(TagGroupId(test_tag_group.id), READER)
    await db_session.rollback()

    db_session.expire_all()
    tag_names = await db_session.scalars(select(TagORM.name))
    group_names = await db_session.scalars(select(TagGroupORM.name))
    assert (list(tag_names), list(group_names)) == (["Test Tag"], ["Test Group"])
