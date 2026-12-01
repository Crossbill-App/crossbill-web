"""Composition root for the one-off Readium backfill that migration 076 runs.

The migration has no container and no request to borrow a session from, so the
real repositories and services are wired here by hand, the way ``src/worker.py``
does for a SAQ task.
"""

import structlog
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.web_reader.commands.backfill_book_locators_use_case import (
    BackfillBookLocatorsUseCase,
)
from src.application.web_reader.commands.backfill_readium_rows_use_case import (
    BackfillReadiumRowsUseCase,
    ReadiumBackfillReport,
)
from src.config import get_settings
from src.infrastructure.common.data_migration_run import run_data_migration
from src.infrastructure.library.repositories import BookRepository
from src.infrastructure.library.services.epub_parser_service import EpubParserService
from src.infrastructure.reading.repositories.highlight_repository import HighlightRepository
from src.infrastructure.reading.repositories.reading_session_repository import (
    ReadingSessionRepository,
)
from src.infrastructure.web_reader.repositories.publication_repository import PublicationRepository
from src.infrastructure.web_reader.services.xpoint_cfi_position_anchor_service import (
    XPointCfiPositionAnchorService,
)

logger = structlog.get_logger(__name__)


async def run_readium_backfill() -> ReadiumBackfillReport:
    """Derive the Readium rows of every book, over a connection pool of this run's own."""
    report = await run_data_migration(
        get_settings().DATABASE_URL,
        lambda db, file_repository: build_readium_backfill(db, file_repository).backfill_all(),
    )
    logger.info("readium_backfill_finished", report=report)
    return report


def build_readium_backfill(
    db: AsyncSession, file_repository: FileRepositoryProtocol
) -> BackfillReadiumRowsUseCase:
    return BackfillReadiumRowsUseCase(
        book_repository=BookRepository(db=db),
        file_repository=file_repository,
        publication_parser=EpubParserService(),
        publication_repository=PublicationRepository(db=db),
        backfill_book_locators_use_case=BackfillBookLocatorsUseCase(
            highlight_repository=HighlightRepository(db=db),
            session_repository=ReadingSessionRepository(db=db),
            position_anchor_service=XPointCfiPositionAnchorService(),
        ),
    )
