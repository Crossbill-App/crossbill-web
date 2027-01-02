from datetime import timedelta

from dependency_injector import containers, providers

from src.application.web_reader.commands.create_highlight_from_locator_use_case import (
    CreateHighlightFromLocatorUseCase,
)
from src.application.web_reader.commands.page_view_push_use_case import (
    PageViewPushUseCase,
)
from src.application.web_reader.commands.start_readium_session_use_case import (
    StartReadiumSessionUseCase,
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
from src.application.web_reader.queries.get_range_locator_use_case import (
    GetRangeLocatorUseCase,
)
from src.application.web_reader.queries.get_reading_position_use_case import (
    GetReadingPositionUseCase,
)
from src.application.web_reader.queries.highlight_locators import HighlightLocators
from src.application.web_reader.services.reading_session_assigner import ReadingSessionAssigner


class WebReaderContainer(containers.DeclarativeContainer):
    """Web reader module use cases and read models."""

    # Dependencies from shared
    publication_repository = providers.Dependency()
    book_repository = providers.Dependency()
    file_repository = providers.Dependency()
    publication_parser = providers.Dependency()
    publication_resource_query = providers.Dependency()
    highlight_locator_query = providers.Dependency()
    reading_position_query = providers.Dependency()
    publication_token_service = providers.Dependency()
    highlight_recorder = providers.Dependency()
    reading_session_recorder = providers.Dependency()
    transaction = providers.Dependency()
    book_lock = providers.Dependency()
    settings = providers.Dependency()
    book_opener = providers.Dependency()
    embedding_enqueuer = providers.Dependency()

    idle_gap = providers.Factory(
        timedelta, seconds=settings.provided.WEB_READING_SESSION_IDLE_GAP_SECONDS
    )
    reading_session_assigner = providers.Factory(
        ReadingSessionAssigner,
        recorder=reading_session_recorder,
        book_lock=book_lock,
        idle_gap=idle_gap,
    )

    # Commands
    create_highlight_from_locator_use_case = providers.Factory(
        CreateHighlightFromLocatorUseCase,
        book_repository=book_repository,
        highlight_recorder=highlight_recorder,
        transaction=transaction,
        file_repository=file_repository,
        book_opener=book_opener,
        embedding_enqueuer=embedding_enqueuer,
    )
    page_view_push_use_case = providers.Factory(
        PageViewPushUseCase,
        book_repository=book_repository,
        reading_session_assigner=reading_session_assigner,
        transaction=transaction,
        file_repository=file_repository,
        book_opener=book_opener,
        idle_gap=idle_gap,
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
    highlight_locators = providers.Factory(
        HighlightLocators,
        file_repository=file_repository,
        book_opener=book_opener,
    )
    get_book_highlight_locators_use_case = providers.Factory(
        GetBookHighlightLocatorsUseCase,
        highlight_locator_query=highlight_locator_query,
        highlight_locators=highlight_locators,
    )
    get_highlight_locator_use_case = providers.Factory(
        GetHighlightLocatorUseCase,
        highlight_locator_query=highlight_locator_query,
        highlight_locators=highlight_locators,
    )
    get_reading_position_use_case = providers.Factory(
        GetReadingPositionUseCase,
        reading_position_query=reading_position_query,
        file_repository=file_repository,
        book_opener=book_opener,
    )
    get_range_locator_use_case = providers.Factory(
        GetRangeLocatorUseCase,
        book_repository=book_repository,
        file_repository=file_repository,
        book_opener=book_opener,
    )
    start_readium_session_use_case = providers.Factory(
        StartReadiumSessionUseCase,
        book_repository=book_repository,
        publication_token_service=publication_token_service,
    )
