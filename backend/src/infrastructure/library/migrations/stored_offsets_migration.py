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
from src.infrastructure.common.data_migration_run import run_data_migration
from src.infrastructure.library.migrations.sql_stored_offsets_store import SqlStoredOffsetsStore
from src.infrastructure.library.services.crossbill_location_book_offsets_service import (
    CrossbillLocationBookOffsetsService,
)


async def run_stored_offsets_migration(database_url: str) -> StoredOffsetsReport:
    """Recompute every stored offset in the database at ``database_url``."""
    return await run_data_migration(database_url, migrate_stored_offsets)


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
