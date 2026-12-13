"""Tags and tag groups, written inside a transaction the calling use case commits."""

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import raiseload

from src.domain.common.value_objects.ids import BookId, TagGroupId, TagId, UserId
from src.domain.tagging.entities.tag import Tag
from src.domain.tagging.entities.tag_group import TagGroup
from src.domain.tagging.exceptions import TagGroupNotFoundError, TagNotFoundError
from src.infrastructure.library.orm.book_model import Book as BookORM
from src.infrastructure.notes.orm.associations import note_tags
from src.infrastructure.reading.orm.associations import highlight_tags
from src.infrastructure.reading.orm.highlight_model import Highlight as HighlightORM
from src.infrastructure.tagging.mappers.tag_group_mapper import TagGroupMapper
from src.infrastructure.tagging.mappers.tag_mapper import TagMapper
from src.infrastructure.tagging.orm.tag_group_model import TagGroup as TagGroupORM
from src.infrastructure.tagging.orm.tag_model import Tag as TagORM

_mapper = TagMapper()
_group_mapper = TagGroupMapper()
# The domain tag carries no highlights; raiseload keeps a read from loading them.
_UNLOADED_HIGHLIGHTS = raiseload(TagORM.highlights)


class TagStore:
    """No method commits: the caller's transaction does."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    # Tags

    async def find_by_id(self, tag_id: TagId, /, user_id: UserId) -> Tag | None:
        orm_model = await self.db.scalar(
            select(TagORM)
            .where(TagORM.id == tag_id.value, TagORM.user_id == user_id.value)
            .options(_UNLOADED_HIGHLIGHTS)
        )
        return _mapper.to_domain(orm_model) if orm_model else None

    async def find_by_ids(self, tag_ids: list[int], /, user_id: UserId) -> list[Tag]:
        if not tag_ids:
            return []
        orm_models = await self.db.scalars(
            select(TagORM)
            .where(TagORM.id.in_(tag_ids), TagORM.user_id == user_id.value)
            .options(_UNLOADED_HIGHLIGHTS)
        )
        return [_mapper.to_domain(orm) for orm in orm_models]

    async def find_by_book_and_name(
        self, book_id: BookId, name: str, user_id: UserId
    ) -> Tag | None:
        orm_model = await self.db.scalar(
            select(TagORM)
            .where(
                TagORM.book_id == book_id.value,
                TagORM.name == name,
                TagORM.user_id == user_id.value,
            )
            .options(_UNLOADED_HIGHLIGHTS)
        )
        return _mapper.to_domain(orm_model) if orm_model else None

    async def find_by_book(self, book_id: BookId, user_id: UserId) -> list[Tag]:
        """Notes have no soft delete: deleting a note cascades away its note_tags rows,
        so any surviving note link is in use."""
        has_active_highlight = (
            select(highlight_tags.c.tag_id)
            .join(HighlightORM, HighlightORM.id == highlight_tags.c.highlight_id)
            .where(
                highlight_tags.c.tag_id == TagORM.id,
                HighlightORM.deleted_at.is_(None),
            )
            .exists()
        )
        has_note = select(note_tags.c.tag_id).where(note_tags.c.tag_id == TagORM.id).exists()
        orm_models = await self.db.scalars(
            select(TagORM)
            .where(
                TagORM.book_id == book_id.value,
                TagORM.user_id == user_id.value,
                or_(has_active_highlight, has_note),
            )
            .order_by(TagORM.name)
            .options(_UNLOADED_HIGHLIGHTS)
        )
        return [_mapper.to_domain(orm) for orm in orm_models]

    async def insert(self, tag: Tag, /) -> Tag:
        orm_model = _mapper.to_orm(tag)
        self.db.add(orm_model)
        await self.db.flush()
        return _mapper.to_domain(orm_model)

    async def update(self, tag: Tag, /) -> Tag:
        """populate_existing makes the returned row, with the group it is in now, the answer."""
        orm_model = await self.db.scalar(
            update(TagORM)
            .where(TagORM.id == tag.id.value, TagORM.user_id == tag.user_id.value)
            .values(name=tag.name, tag_group_id=tag.tag_group_id)
            .returning(TagORM)
            .options(_UNLOADED_HIGHLIGHTS),
            execution_options={"populate_existing": True},
        )
        if orm_model is None:
            raise TagNotFoundError(tag.id.value)
        return _mapper.to_domain(orm_model)

    async def delete_in_book(self, tag_id: TagId, book_id: BookId, user_id: UserId) -> bool:
        """The tag's links go by the foreign keys' ON DELETE rules."""
        deleted_id = await self.db.scalar(
            delete(TagORM)
            .where(
                TagORM.id == tag_id.value,
                TagORM.book_id == book_id.value,
                TagORM.user_id == user_id.value,
            )
            .returning(TagORM.id)
        )
        return deleted_id is not None

    # Tag groups

    async def find_group_by_id(self, group_id: TagGroupId, book_id: BookId) -> TagGroup | None:
        orm_model = await self.db.scalar(
            select(TagGroupORM).where(
                TagGroupORM.id == group_id.value, TagGroupORM.book_id == book_id.value
            )
        )
        return _group_mapper.to_domain(orm_model) if orm_model else None

    async def find_group_by_name(self, book_id: BookId, name: str) -> TagGroup | None:
        orm_model = await self.db.scalar(
            select(TagGroupORM).where(
                TagGroupORM.book_id == book_id.value, TagGroupORM.name == name
            )
        )
        return _group_mapper.to_domain(orm_model) if orm_model else None

    async def insert_group(self, group: TagGroup, /) -> TagGroup:
        orm_model = _group_mapper.to_orm(group)
        self.db.add(orm_model)
        await self.db.flush()
        return _group_mapper.to_domain(orm_model)

    async def update_group(self, group: TagGroup, /) -> TagGroup:
        orm_model = await self.db.scalar(
            update(TagGroupORM)
            .where(TagGroupORM.id == group.id.value, TagGroupORM.book_id == group.book_id.value)
            .values(name=group.name)
            .returning(TagGroupORM),
            execution_options={"populate_existing": True},
        )
        if orm_model is None:
            raise TagGroupNotFoundError(group.id.value)
        return _group_mapper.to_domain(orm_model)

    async def delete_group(self, group_id: TagGroupId, user_id: UserId) -> bool:
        """A group has no owner of its own: it belongs to whoever owns its book. Its
        tags lose their group by the foreign key's ON DELETE SET NULL."""
        owned_books = select(BookORM.id).where(BookORM.user_id == user_id.value)
        deleted_id = await self.db.scalar(
            delete(TagGroupORM)
            .where(TagGroupORM.id == group_id.value, TagGroupORM.book_id.in_(owned_books))
            .returning(TagGroupORM.id)
        )
        return deleted_id is not None
