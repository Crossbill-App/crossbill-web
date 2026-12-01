"""The scaffolding every data migration's composition root runs its use case in."""

from collections.abc import Awaitable, Callable

from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.config import get_settings
from src.database import build_engine, build_session_factory
from src.infrastructure.library.repositories.file_repository_factory import build_file_repository


async def run_data_migration[T](
    database_url: str,
    work: Callable[[AsyncSession, FileRepositoryProtocol], Awaitable[T]],
) -> T:
    """Run ``work`` over a connection pool of its own, with the book files the settings name.

    The pool is disposed before returning: the migration process carries on over
    Alembic's own connection, and nothing may outlive the loop ``asyncio.run`` closes.
    """
    engine = build_engine(database_url)
    try:
        async with build_session_factory(engine)() as db:
            return await work(db, build_file_repository(get_settings()))
    finally:
        await engine.dispose()
