from dependency_injector import containers, providers

from src.application.semantic.services.embedding_enqueuer import EmbeddingEnqueuer
from src.application.semantic.services.text_index_enqueuer import TextIndexEnqueuer
from src.config import get_settings
from src.containers.analytics import AnalyticsContainer
from src.containers.identity import IdentityContainer
from src.containers.jobs import JobsContainer
from src.containers.learning import LearningContainer
from src.containers.library import LibraryContainer
from src.containers.notes import NotesContainer
from src.containers.reading import ReadingContainer
from src.containers.reflection import ReflectionContainer
from src.containers.semantic import SemanticContainer
from src.containers.shared import SharedContainer
from src.containers.tagging import TaggingContainer
from src.containers.web_reader import WebReaderContainer
from src.database import current_db_session


class RootContainer(containers.DeclarativeContainer):
    """Root DI container composing module sub-containers."""

    # Resolved per call from the context-bound session rather than overridden on
    # this process-wide container: an override is visible to every concurrent
    # request, so two in flight at once could resolve each other's session.
    db = providers.Callable(current_db_session)

    settings = providers.Object(get_settings())

    shared = providers.Container(SharedContainer, db=db, settings=settings)

    # Declared before the sub-containers that consume it. The enqueuer lives at
    # the root because it needs both the process-wide queue (overridden in
    # main.py once connected) and the shared batch repository.
    job_queue_service = providers.Dependency()

    embedding_enqueuer = providers.Factory(
        EmbeddingEnqueuer,
        queue_service=job_queue_service,
        batch_repo=shared.job_batch_repository,
        settings=settings,
    )

    text_index_enqueuer = providers.Factory(
        TextIndexEnqueuer, queue_service=job_queue_service, settings=settings
    )

    identity = providers.Container(
        IdentityContainer,
        settings=settings,
        user_repository=shared.user_repository,
        password_service=shared.password_service,
        token_service=shared.token_service,
        refresh_token_repository=shared.refresh_token_repository,
    )

    reading = providers.Container(
        ReadingContainer,
        book_repository=shared.book_repository,
        tag_store=shared.tag_store,
        chapter_repository=shared.chapter_repository,
        highlight_recorder=shared.highlight_recorder,
        highlight_store=shared.highlight_store,
        reading_session_recorder=shared.reading_session_recorder,
        transaction=shared.transaction,
        chapter_digest_repository=shared.chapter_digest_repository,
        highlight_label_repository=shared.highlight_label_repository,
        file_repository=shared.file_repository,
        label_resolution_service=shared.label_resolution_service,
        book_opener=shared.book_opener,
        chapter_content_reader=shared.chapter_content_reader,
        ai_service=shared.ai_service,
        book_statistics_query=shared.book_statistics_query,
        library_reading_activity_query=shared.library_reading_activity_query,
        recent_captures_query=shared.recent_captures_query,
        highlight_label_query=shared.highlight_label_query,
        highlight_search_query=shared.highlight_search_query,
        highlight_query=shared.highlight_query,
        reading_session_query=shared.reading_session_query,
        ereader_digest_query=shared.ereader_digest_query,
        ereader_highlights_query=shared.ereader_highlights_query,
        embedding_enqueuer=embedding_enqueuer,
        embedding_repository=shared.embedding_repository,
    )

    tagging = providers.Container(
        TaggingContainer,
        tag_store=shared.tag_store,
        book_repository=shared.book_repository,
        transaction=shared.transaction,
    )

    web_reader = providers.Container(
        WebReaderContainer,
        publication_repository=shared.publication_repository,
        book_repository=shared.book_repository,
        file_repository=shared.file_repository,
        publication_parser=shared.publication_parser,
        publication_resource_query=shared.publication_resource_query,
        highlight_locator_query=shared.highlight_locator_query,
        reading_position_query=shared.reading_position_query,
        publication_token_service=shared.publication_token_service,
        highlight_recorder=shared.highlight_recorder,
        reading_session_recorder=shared.reading_session_recorder,
        transaction=shared.transaction,
        book_lock=shared.book_lock,
        settings=settings,
        book_opener=shared.readium_book_opener,
        embedding_enqueuer=embedding_enqueuer,
    )

    library = providers.Container(
        LibraryContainer,
        book_repository=shared.book_repository,
        chapter_repository=shared.chapter_repository,
        file_repository=shared.file_repository,
        epub_parser=shared.epub_parser,
        book_opener=shared.book_opener,
        cover_image_service=shared.cover_image_service,
        book_offsets_store=shared.book_offsets_store,
        book_lock=shared.book_lock,
        transaction=shared.transaction,
        book_details_query=shared.book_details_query,
        book_list_query=shared.book_list_query,
        text_index_enqueuer=text_index_enqueuer,
    )

    learning = providers.Container(
        LearningContainer,
        flashcard_repository=shared.flashcard_repository,
        highlight_store=shared.highlight_store,
        book_repository=shared.book_repository,
        chapter_repository=shared.chapter_repository,
        chapter_content_reader=shared.chapter_content_reader,
        ai_service=shared.ai_service,
        ai_chat_session_repository=shared.ai_chat_session_repository,
        chapter_digest_repository=shared.chapter_digest_repository,
        note_repository=shared.note_repository,
        book_flashcard_query=shared.book_flashcard_query,
        due_flashcard_query=shared.due_flashcard_query,
        chapter_generation_context=shared.chapter_generation_context,
        review_scheduler=shared.review_scheduler,
    )

    notes = providers.Container(
        NotesContainer,
        note_repository=shared.note_repository,
        book_repository=shared.book_repository,
        chapter_repository=shared.chapter_repository,
        highlight_store=shared.highlight_store,
        tag_store=shared.tag_store,
        note_query=shared.note_query,
        embedding_enqueuer=embedding_enqueuer,
    )

    reflection = providers.Container(
        ReflectionContainer,
        book_reflection_repository=shared.book_reflection_repository,
        book_repository=shared.book_repository,
        note_repository=shared.note_repository,
    )

    analytics = providers.Container(
        AnalyticsContainer,
        analytics_consent_repository=shared.analytics_consent_repository,
        analytics_event_repository=shared.analytics_event_repository,
        book_repository=shared.book_repository,
        chapter_repository=shared.chapter_repository,
    )

    jobs = providers.Container(
        JobsContainer,
        job_batch_repository=shared.job_batch_repository,
        job_batch_query=shared.job_batch_query,
        job_queue_service=job_queue_service,
        chapter_repository=shared.chapter_repository,
        book_repository=shared.book_repository,
        chapter_digest_repository=shared.chapter_digest_repository,
    )

    semantic = providers.Container(
        SemanticContainer,
        content_source=shared.content_source,
        ranked_search=shared.ranked_search,
        job_batch_repository=shared.job_batch_repository,
        job_queue_service=job_queue_service,
        book_repository=shared.book_repository,
        semantic_search_query=shared.semantic_search_query,
        search_hydration_query=shared.search_hydration_query,
        book_list_query=shared.book_list_query,
        text_index_store=shared.text_index_store,
        chapter_repository=shared.chapter_repository,
        book_lock=shared.book_lock,
        transaction=shared.transaction,
        file_repository=shared.file_repository,
        book_opener=shared.book_opener,
        embedding_client=shared.embedding_client,
        settings=settings,
    )
