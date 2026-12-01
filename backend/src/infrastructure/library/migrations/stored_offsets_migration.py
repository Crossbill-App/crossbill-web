"""Composition root for the migrations that recompute every stored Character Offset.

A migration has no container and no request to borrow a session from, so the real
adapters are wired here by hand.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.migrations.migrate_stored_offsets_use_case import (
    MigrateStoredOffsetsUseCase,
    StoredOffsetsReport,
)
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.config import get_settings
from src.database import dispose_engine, get_session_factory, initialize_database
from src.infrastructure.library.migrations.sql_stored_offsets_store import SqlStoredOffsetsStore
from src.infrastructure.library.repositories.file_repository_factory import build_file_repository
from src.infrastructure.library.services.crossbill_location_book_offsets_service import (
    CrossbillLocationBookOffsetsService,
)


async def run_stored_offsets_migration() -> StoredOffsetsReport:
    """Recompute every stored offset over a connection pool of this run's own."""
    settings = get_settings()
    initialize_database(settings)
    try:
        async with get_session_factory(settings)() as db:
            return await migrate_stored_offsets(db, build_file_repository(settings))
    finally:
        # The migration process carries on over Alembic's own connection, and nothing
        # may outlive the event loop ``asyncio.run`` is about to close.
        await dispose_engine()


async def migrate_stored_offsets(
    db: AsyncSession, file_repository: FileRepositoryProtocol
) -> StoredOffsetsReport:
    """Recompute every stored offset in one transaction, committed only if every book succeeds."""
    use_case = MigrateStoredOffsetsUseCase(
        store=SqlStoredOffsetsStore(db),
        file_repository=file_repository,
        book_offsets_service=CrossbillLocationBookOffsetsService(),
    )
    try:
        report = await use_case.migrate_all()
    except BaseException:
        await db.rollback()
        raise
    await db.commit()
    return report
