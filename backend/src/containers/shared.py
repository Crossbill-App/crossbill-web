from datetime import timedelta

from dependency_injector import containers, providers
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.reading.services.chapter_content_reader import ChapterContentReader
from src.application.reading.services.highlight_recorder import HighlightRecorder
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.application.reading.services.reading_session_recorder import ReadingSessionRecorder
from src.application.semantic.queries.book_text_search_use_case import BookTextSearchUseCase
from src.application.semantic.queries.own_content_search_use_case import OwnContentSearchUseCase
from src.application.semantic.queries.ranked_search import RankedSearch
from src.application.semantic.queries.search_scope import SearchScopeResolver
from src.domain.reading.services.library_reading_activity_calculator import (
    LibraryReadingActivityCalculator,
)
from src.domain.reading.services.library_reading_statistics_calculator import (
    LibraryReadingStatisticsCalculator,
)
from src.domain.reading.services.reading_activity_calculator import (
    ReadingActivityCalculator,
)
from src.domain.reading.services.reading_statistics_calculator import (
    ReadingStatisticsCalculator,
)
from src.infrastructure.ai.ai_service import AIService
from src.infrastructure.ai.repositories.ai_usage_repository import AIUsageRepository
from src.infrastructure.analytics.repositories.analytics_consent_repository import (
    AnalyticsConsentRepository,
)
from src.infrastructure.analytics.repositories.analytics_event_repository import (
    AnalyticsEventRepository,
)
from src.infrastructure.common.transaction import SqlAlchemyTransaction
from src.infrastructure.identity.repositories.refresh_token_repository import RefreshTokenRepository
from src.infrastructure.identity.repositories.user_repository import UserRepository
from src.infrastructure.identity.services.password_service_adapter import PasswordServiceAdapter
from src.infrastructure.identity.services.token_service_adapter import TokenServiceAdapter
from src.infrastructure.jobs.queries.job_batch_query import JobBatchQuery
from src.infrastructure.jobs.repositories.job_batch_repository import JobBatchRepository
from src.infrastructure.learning.generation.sql_chapter_generation_context import (
    SqlChapterGenerationContext,
)
from src.infrastructure.learning.generation.sql_chapter_material import SqlChapterMaterial
from src.infrastructure.learning.queries.book_flashcard_query import BookFlashcardQuery
from src.infrastructure.learning.queries.due_flashcard_query import DueFlashcardQuery
from src.infrastructure.learning.repositories.ai_chat_session_repository import (
    AIChatSessionRepository,
)
from src.infrastructure.learning.repositories.flashcard_repository import FlashcardRepository
from src.infrastructure.learning.services.fsrs_review_scheduler import FsrsReviewScheduler
from src.infrastructure.library.queries.book_details_query import BookDetailsQuery
from src.infrastructure.library.queries.book_list_query import BookListQuery
from src.infrastructure.library.repositories import BookOffsetsStore, BookRepository, BookRowLock
from src.infrastructure.library.repositories.chapter_repository import ChapterRepository
from src.infrastructure.library.repositories.file_repository import FileRepository
from src.infrastructure.library.repositories.s3_file_repository import build_s3_file_repository
from src.infrastructure.library.services import epub_parser as library_epub_parser
from src.infrastructure.library.services.cover_image_service import CoverImageService
from src.infrastructure.library.services.crossbill_location_book_opener import (
    CrossbillLocationBookOpener,
)
from src.infrastructure.notes.queries.note_query import NoteQuery
from src.infrastructure.notes.repositories.note_repository import NoteRepository
from src.infrastructure.reading.queries.book_statistics_query import BookStatisticsQuery
from src.infrastructure.reading.queries.chapter_coverage_query import ChapterCoverageQuery
from src.infrastructure.reading.queries.ereader_digest_query import EreaderDigestQuery
from src.infrastructure.reading.queries.ereader_highlights_query import EreaderHighlightsQuery
from src.infrastructure.reading.queries.highlight_label_query import HighlightLabelQuery
from src.infrastructure.reading.queries.highlight_query import HighlightQuery
from src.infrastructure.reading.queries.highlight_search_query import HighlightSearchQuery
from src.infrastructure.reading.queries.library_reading_activity_query import (
    LibraryReadingActivityQuery,
)
from src.infrastructure.reading.queries.reading_session_query import ReadingSessionQuery
from src.infrastructure.reading.queries.recent_captures_query import RecentCapturesQuery
from src.infrastructure.reading.repositories import (
    HighlightLabelRepository,
)
from src.infrastructure.reading.repositories.chapter_digest_repository import (
    ChapterDigestRepository,
)
from src.infrastructure.reading.repositories.highlight_store import HighlightStore
from src.infrastructure.reading.repositories.reading_session_store import ReadingSessionStore
from src.infrastructure.reflection.repositories.book_reflection_repository import (
    BookReflectionRepository,
)
from src.infrastructure.semantic.clients.lazy_embedding_client import LazyEmbeddingClient
from src.infrastructure.semantic.content.content_source import ContentSource
from src.infrastructure.semantic.queries.book_text_search_query import BookTextSearchQuery
from src.infrastructure.semantic.queries.search_hydration_query import SearchHydrationQuery
from src.infrastructure.semantic.queries.semantic_search_query import SemanticSearchQuery
from src.infrastructure.semantic.repositories.embedding_repository import EmbeddingRepository
from src.infrastructure.semantic.repositories.text_index_store import TextIndexStore
from src.infrastructure.tagging.repositories import TagStore
from src.infrastructure.web_reader.queries.highlight_locator_query import HighlightLocatorQuery
from src.infrastructure.web_reader.queries.publication_resource_query import (
    PublicationResourceQuery,
)
from src.infrastructure.web_reader.queries.reading_position_query import ReadingPositionQuery
from src.infrastructure.web_reader.repositories.publication_repository import (
    PublicationRepository,
)
from src.infrastructure.web_reader.services import epub_publication_parser
from src.infrastructure.web_reader.services.crossbill_location_readium_book_opener import (
    CrossbillLocationReadiumBookOpener,
)
from src.infrastructure.web_reader.services.publication_token_service_adapter import (
    PublicationTokenServiceAdapter,
)


class SharedContainer(containers.DeclarativeContainer):
    """Shared repositories, infrastructure services, and domain services."""

    db = providers.Dependency(instance_of=AsyncSession)
    settings = providers.Dependency()

    transaction = providers.Factory(SqlAlchemyTransaction, db=db)

    # Repositories
    book_repository = providers.Factory(BookRepository, db=db)
    highlight_store = providers.Factory(HighlightStore, db=db)
    tag_store = providers.Factory(TagStore, db=db)
    chapter_repository = providers.Factory(ChapterRepository, db=db)
    book_offsets_store = providers.Factory(BookOffsetsStore, db=db)
    note_repository = providers.Factory(NoteRepository, db=db)
    book_reflection_repository = providers.Factory(BookReflectionRepository, db=db)
    analytics_consent_repository = providers.Factory(AnalyticsConsentRepository, db=db)
    analytics_event_repository = providers.Factory(AnalyticsEventRepository, db=db)
    reading_session_store = providers.Factory(ReadingSessionStore, db=db)
    flashcard_repository = providers.Factory(FlashcardRepository, db=db)
    chapter_digest_repository = providers.Factory(ChapterDigestRepository, db=db)
    highlight_label_repository = providers.Factory(HighlightLabelRepository, db=db)
    publication_repository = providers.Factory(PublicationRepository, db=db)
    book_lock = providers.Factory(BookRowLock, db=db)
    file_repository = providers.Selector(
        providers.Callable(
            lambda settings: "s3" if settings.s3_enabled else "local", settings=settings
        ),
        s3=providers.Singleton(
            build_s3_file_repository,
            settings=settings,
        ),
        local=providers.Factory(FileRepository),
    )

    # AI
    ai_usage_repository = providers.Factory(AIUsageRepository, db=db)
    chapter_material = providers.Factory(SqlChapterMaterial, db=db)

    # Infrastructure services (no db dependency)
    epub_parser = providers.Object(library_epub_parser)
    publication_parser = providers.Object(epub_publication_parser)
    book_opener = providers.Factory(CrossbillLocationBookOpener)
    readium_book_opener = providers.Factory(CrossbillLocationReadiumBookOpener)
    cover_image_service = providers.Factory(CoverImageService)
    review_scheduler = providers.Singleton(FsrsReviewScheduler)

    # Identity services
    user_repository = providers.Factory(UserRepository, db=db)
    password_service = providers.Singleton(PasswordServiceAdapter)
    token_service = providers.Singleton(TokenServiceAdapter)
    publication_token_service = providers.Singleton(PublicationTokenServiceAdapter)
    refresh_token_repository = providers.Factory(RefreshTokenRepository, db=db)

    # Domain services
    reading_activity_calculator = providers.Factory(ReadingActivityCalculator)
    reading_statistics_calculator = providers.Factory(
        ReadingStatisticsCalculator,
        activity_calculator=reading_activity_calculator,
    )
    library_reading_activity_calculator = providers.Factory(
        LibraryReadingActivityCalculator,
        activity_calculator=reading_activity_calculator,
    )
    library_reading_statistics_calculator = providers.Factory(LibraryReadingStatisticsCalculator)

    # Application services (with deps)
    label_resolution_service = providers.Factory(
        LabelResolutionService,
        highlight_label_repository=highlight_label_repository,
    )
    highlight_recorder = providers.Factory(
        HighlightRecorder, store=highlight_store, chapter_repository=chapter_repository
    )
    reading_session_recorder = providers.Factory(
        ReadingSessionRecorder,
        store=reading_session_store,
        minimum_reading_time=providers.Factory(
            timedelta, seconds=settings.provided.MINIMUM_READING_TIME_SECONDS
        ),
    )

    # Query services (read models); like repositories, these take the session
    chapter_coverage_query = providers.Factory(ChapterCoverageQuery, db=db)
    book_details_query = providers.Factory(
        BookDetailsQuery,
        db=db,
        label_resolution_service=label_resolution_service,
        chapter_coverage_query=chapter_coverage_query,
    )
    book_list_query = providers.Factory(BookListQuery, db=db)
    note_query = providers.Factory(NoteQuery, db=db)
    book_flashcard_query = providers.Factory(
        BookFlashcardQuery,
        db=db,
        label_resolution_service=label_resolution_service,
    )
    due_flashcard_query = providers.Factory(DueFlashcardQuery, db=db)
    chapter_generation_context = providers.Factory(SqlChapterGenerationContext, db=db)
    chapter_content_reader = providers.Factory(
        ChapterContentReader,
        chapter_repo=chapter_repository,
        book_repo=book_repository,
        file_repo=file_repository,
        book_opener=book_opener,
    )
    book_statistics_query = providers.Factory(
        BookStatisticsQuery,
        db=db,
        statistics_calculator=reading_statistics_calculator,
    )
    library_reading_activity_query = providers.Factory(
        LibraryReadingActivityQuery,
        db=db,
        activity_calculator=library_reading_activity_calculator,
        statistics_calculator=library_reading_statistics_calculator,
    )
    recent_captures_query = providers.Factory(
        RecentCapturesQuery,
        db=db,
        label_resolution_service=label_resolution_service,
    )
    ereader_digest_query = providers.Factory(EreaderDigestQuery, db=db)
    ereader_highlights_query = providers.Factory(EreaderHighlightsQuery, db=db)
    highlight_label_query = providers.Factory(HighlightLabelQuery, db=db)
    highlight_search_query = providers.Factory(
        HighlightSearchQuery,
        db=db,
        label_resolution_service=label_resolution_service,
    )
    highlight_query = providers.Factory(
        HighlightQuery,
        db=db,
        label_resolution_service=label_resolution_service,
    )
    reading_session_query = providers.Factory(
        ReadingSessionQuery,
        db=db,
        label_resolution_service=label_resolution_service,
    )
    publication_resource_query = providers.Factory(
        PublicationResourceQuery,
        db=db,
        file_repository=file_repository,
    )
    highlight_locator_query = providers.Factory(HighlightLocatorQuery, db=db)
    reading_position_query = providers.Factory(ReadingPositionQuery, db=db)

    # Learning repositories
    ai_chat_session_repository = providers.Factory(AIChatSessionRepository, db=db)

    # Jobs
    job_batch_repository = providers.Factory(JobBatchRepository, db=db)
    job_batch_query = providers.Factory(JobBatchQuery, db=db)

    # Semantic search (embeddings). The client is settings-driven and provider is
    # only a base URL, so a process-wide singleton is fine; the repository is
    # per-request like every other db-bound provider. LazyEmbeddingClient defers
    # the settings check to first use, so resolving an endpoint's dependencies
    # cannot fail before the feature gate answers.
    embedding_client = providers.Singleton(LazyEmbeddingClient, settings=settings)
    embedding_repository = providers.Factory(EmbeddingRepository, db=db)
    text_index_store = providers.Factory(TextIndexStore, db=db)
    content_source = providers.Factory(ContentSource, db=db, settings=settings)
    semantic_search_query = providers.Factory(SemanticSearchQuery, db=db)
    search_hydration_query = providers.Factory(SearchHydrationQuery, db=db)
    ranked_search = providers.Factory(
        RankedSearch,
        query=semantic_search_query,
        client=embedding_client,
        hydration=search_hydration_query,
    )
    own_content_search_use_case = providers.Factory(
        OwnContentSearchUseCase, ranked_search=ranked_search
    )
    book_text_search_query = providers.Factory(BookTextSearchQuery, db=db, settings=settings)
    book_text_search_use_case = providers.Factory(
        BookTextSearchUseCase,
        query=book_text_search_query,
        client=embedding_client,
        books=book_list_query,
    )
    search_scope_resolver = providers.Factory(
        SearchScopeResolver, chapters=chapter_repository, books=book_list_query
    )

    # After the reads its tools use
    ai_service = providers.Factory(
        AIService,
        usage_repository=ai_usage_repository,
        chapter_material=chapter_material,
        book_list_query=book_list_query,
        search_scope_resolver=search_scope_resolver,
        own_content_search_use_case=own_content_search_use_case,
        book_text_search_use_case=book_text_search_use_case,
    )
