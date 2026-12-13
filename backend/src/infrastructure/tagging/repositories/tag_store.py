"""Writes of tags inside a transaction the calling use case commits."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.tagging.entities.tag import Tag
from src.infrastructure.tagging.mappers.tag_mapper import TagMapper

_mapper = TagMapper()


class TagStore:
    """No method commits: the caller's transaction does."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def insert(self, tag: Tag, /) -> Tag:
        orm_model = _mapper.to_orm(tag)
        self.db.add(orm_model)
        await self.db.flush()
        return _mapper.to_domain(orm_model)
