from dependency_injector import containers, providers

from src.application.semantic.services.embedding_enqueuer import EmbeddingEnqueuer
from src.config import get_settings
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
        bookmark_repository=shared.bookmark_repository,
        highlight_repository=shared.highlight_repository,
        tag_repository=shared.tag_repository,
        chapter_repository=shared.chapter_repository,
        reading_session_repository=shared.reading_session_repository,
        chapter_digest_repository=shared.chapter_digest_repository,
        highlight_style_repository=shared.highlight_style_repository,
        file_repository=shared.file_repository,
        highlight_deduplication_service=shared.highlight_deduplication_service,
        label_resolution_service=shared.label_resolution_service,
        epub_position_index_service=shared.epub_position_index_service,
        book_offsets_service=shared.book_offsets_service,
        position_anchor_service=shared.position_anchor_service,
        chapter_text_reader=shared.chapter_text_reader,
        ai_service=shared.ai_service,
        book_statistics_query=shared.book_statistics_query,
        library_reading_activity_query=shared.library_reading_activity_query,
        recent_captures_query=shared.recent_captures_query,
        bookmark_query=shared.bookmark_query,
        highlight_label_query=shared.highlight_label_query,
        highlight_search_query=shared.highlight_search_query,
        reading_session_query=shared.reading_session_query,
        ereader_digest_query=shared.ereader_digest_query,
        ereader_highlights_query=shared.ereader_highlights_query,
        embedding_enqueuer=embedding_enqueuer,
        embedding_repository=shared.embedding_repository,
    )

    tagging = providers.Container(
        TaggingContainer,
        tag_repository=shared.tag_repository,
        book_repository=shared.book_repository,
    )

    # Declared before library, which uploads the EPUB that drives the locator backfill.
    web_reader = providers.Container(
        WebReaderContainer,
        publication_repository=shared.publication_repository,
        book_repository=shared.book_repository,
        file_repository=shared.file_repository,
        publication_parser=shared.epub_parser_service,
        publication_resource_query=shared.publication_resource_query,
        highlight_locator_query=shared.highlight_locator_query,
        resume_position_query=shared.resume_position_query,
        publication_token_service=shared.publication_token_service,
        highlight_repository=shared.highlight_repository,
        reading_session_repository=shared.reading_session_repository,
        position_anchor_service=shared.position_anchor_service,
        web_reading_position_repository=shared.web_reading_position_repository,
        position_index_service=shared.epub_position_index_service,
        book_offsets_service=shared.book_offsets_service,
        chapter_repository=shared.chapter_repository,
        highlight_style_repository=shared.highlight_style_repository,
        chapter_position_resolver=shared.chapter_position_resolver,
        embedding_enqueuer=embedding_enqueuer,
    )

    library = providers.Container(
        LibraryContainer,
        book_repository=shared.book_repository,
        chapter_repository=shared.chapter_repository,
        highlight_repository=shared.highlight_repository,
        reading_session_repository=shared.reading_session_repository,
        file_repository=shared.file_repository,
        epub_parser_service=shared.epub_parser_service,
        epub_position_index_service=shared.epub_position_index_service,
        book_offsets_service=shared.book_offsets_service,
        book_offsets_store=shared.book_offsets_store,
        cover_image_service=shared.cover_image_service,
        publication_repository=shared.publication_repository,
        book_details_query=shared.book_details_query,
        book_list_query=shared.book_list_query,
        backfill_book_locators_use_case=web_reader.backfill_book_locators_use_case,
    )

    learning = providers.Container(
        LearningContainer,
        flashcard_repository=shared.flashcard_repository,
        highlight_repository=shared.highlight_repository,
        book_repository=shared.book_repository,
        chapter_repository=shared.chapter_repository,
        chapter_text_reader=shared.chapter_text_reader,
        ai_service=shared.ai_service,
        ai_chat_session_repository=shared.ai_chat_session_repository,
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
        highlight_repository=shared.highlight_repository,
        tag_repository=shared.tag_repository,
        note_query=shared.note_query,
        embedding_enqueuer=embedding_enqueuer,
    )

    reflection = providers.Container(
        ReflectionContainer,
        book_reflection_repository=shared.book_reflection_repository,
        book_repository=shared.book_repository,
        note_repository=shared.note_repository,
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
        embedding_client=shared.embedding_client,
        job_batch_repository=shared.job_batch_repository,
        job_queue_service=job_queue_service,
        book_repository=shared.book_repository,
        semantic_search_query=shared.semantic_search_query,
        search_hydration_query=shared.search_hydration_query,
        book_list_query=shared.book_list_query,
    )
