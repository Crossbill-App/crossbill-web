"""The transaction over the request's database session, which every adapter shares."""

from sqlalchemy.ext.asyncio import AsyncSession


class SqlAlchemyTransaction:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def commit(self) -> None:
        await self.db.commit()

    async def rollback(self) -> None:
        await self.db.rollback()
