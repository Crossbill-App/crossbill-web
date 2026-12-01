from dependency_injector import containers, providers

from src.application.web_reader.commands.backfill_book_locators_use_case import (
    BackfillBookLocatorsUseCase,
)
from src.application.web_reader.commands.backfill_readium_rows_use_case import (
    BackfillReadiumRowsUseCase,
)
from src.application.web_reader.commands.create_highlight_from_locator_use_case import (
    CreateHighlightFromLocatorUseCase,
)
from src.application.web_reader.commands.save_reading_position_use_case import (
    SaveReadingPositionUseCase,
)
from src.application.web_reader.commands.start_publication_session_use_case import (
    StartPublicationSessionUseCase,
)
from src.application.web_reader.queries.get_book_highlight_locators_use_case import (
    GetBookHighlightLocatorsUseCase,
)
from src.application.web_reader.queries.get_highlight_locator_use_case import (
    GetHighlightLocatorUseCase,
)
from src.application.web_reader.queries.get_publication_positions_use_case import (
    GetPublicationPositionsUseCase,
)
from src.application.web_reader.queries.get_publication_resource_use_case import (
    GetPublicationResourceUseCase,
)
from src.application.web_reader.queries.get_publication_use_case import GetPublicationUseCase
from src.application.web_reader.queries.get_resume_position_use_case import (
    GetResumePositionUseCase,
)


class WebReaderContainer(containers.DeclarativeContainer):
    """Web reader module use cases and read models."""

    # Dependencies from shared
    publication_repository = providers.Dependency()
    book_repository = providers.Dependency()
    file_repository = providers.Dependency()
    publication_parser = providers.Dependency()
    publication_resource_query = providers.Dependency()
    highlight_locator_query = providers.Dependency()
    resume_position_query = providers.Dependency()
    publication_token_service = providers.Dependency()
    highlight_repository = providers.Dependency()
    reading_session_repository = providers.Dependency()
    position_anchor_service = providers.Dependency()
    web_reading_position_repository = providers.Dependency()
    position_index_service = providers.Dependency()
    book_offsets_service = providers.Dependency()
    chapter_repository = providers.Dependency()
    highlight_style_repository = providers.Dependency()
    chapter_position_resolver = providers.Dependency()
    embedding_enqueuer = providers.Dependency()

    # Ingest rather than a read: driven by the library module's EPUB upload and by #841's backfill
    backfill_book_locators_use_case = providers.Factory(
        BackfillBookLocatorsUseCase,
        highlight_repository=highlight_repository,
        session_repository=reading_session_repository,
        position_anchor_service=position_anchor_service,
    )
    # No request reaches this one: migration 076 runs it through its own
    # composition root. Declared here so the composition is stated in one place.
    backfill_readium_rows_use_case = providers.Factory(
        BackfillReadiumRowsUseCase,
        book_repository=book_repository,
        file_repository=file_repository,
        publication_parser=publication_parser,
        publication_repository=publication_repository,
        backfill_book_locators_use_case=backfill_book_locators_use_case,
    )

    # Commands
    create_highlight_from_locator_use_case = providers.Factory(
        CreateHighlightFromLocatorUseCase,
        book_repository=book_repository,
        highlight_repository=highlight_repository,
        chapter_repository=chapter_repository,
        highlight_style_repository=highlight_style_repository,
        position_anchor_service=position_anchor_service,
        file_repository=file_repository,
        position_index_service=position_index_service,
        book_offsets_service=book_offsets_service,
        chapter_position_resolver=chapter_position_resolver,
        embedding_enqueuer=embedding_enqueuer,
    )
    save_reading_position_use_case = providers.Factory(
        SaveReadingPositionUseCase,
        book_repository=book_repository,
        position_repository=web_reading_position_repository,
        session_repository=reading_session_repository,
        position_anchor_service=position_anchor_service,
        file_repository=file_repository,
        position_index_service=position_index_service,
        book_offsets_service=book_offsets_service,
    )

    # Read models
    get_publication_use_case = providers.Factory(
        GetPublicationUseCase,
        publication_repository=publication_repository,
        book_repository=book_repository,
        file_repository=file_repository,
        publication_parser=publication_parser,
    )
    get_publication_positions_use_case = providers.Factory(
        GetPublicationPositionsUseCase,
        get_publication_use_case=get_publication_use_case,
    )
    get_publication_resource_use_case = providers.Factory(
        GetPublicationResourceUseCase,
        publication_resource_query=publication_resource_query,
        get_publication_use_case=get_publication_use_case,
    )
    get_book_highlight_locators_use_case = providers.Factory(
        GetBookHighlightLocatorsUseCase,
        highlight_locator_query=highlight_locator_query,
    )
    get_highlight_locator_use_case = providers.Factory(
        GetHighlightLocatorUseCase,
        highlight_locator_query=highlight_locator_query,
    )
    get_resume_position_use_case = providers.Factory(
        GetResumePositionUseCase,
        resume_position_query=resume_position_query,
    )
    start_publication_session_use_case = providers.Factory(
        StartPublicationSessionUseCase,
        book_repository=book_repository,
        publication_token_service=publication_token_service,
    )
