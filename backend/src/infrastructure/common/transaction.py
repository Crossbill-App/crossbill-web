"""The request's database session as the transaction a use case commits."""

from sqlalchemy.ext.asyncio import AsyncSession

from src.infrastructure.common.sql import commit_or_rollback


class SessionTransaction:
    """Commits the request's database session, rolling it back if the commit fails."""

    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def commit(self) -> None:
        await commit_or_rollback(self.db)
