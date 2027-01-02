"""DI container for the semantic (embeddings) context."""

from dependency_injector import containers, providers

from src.application.semantic.commands.enqueue_content_embeddings_use_case import (
    EnqueueContentEmbeddingsUseCase,
)
from src.application.semantic.commands.index_book_text_use_case import IndexBookTextUseCase
from src.application.semantic.queries.global_search_use_case import GlobalSearchUseCase
from src.application.semantic.queries.related_content_use_case import RelatedContentUseCase


class SemanticContainer(containers.DeclarativeContainer):
    """Container for semantic-search use cases."""

    content_source = providers.Dependency()
    ranked_search = providers.Dependency()
    job_batch_repository = providers.Dependency()
    job_queue_service = providers.Dependency()
    book_repository = providers.Dependency()
    semantic_search_query = providers.Dependency()
    search_hydration_query = providers.Dependency()
    book_list_query = providers.Dependency()
    text_index_store = providers.Dependency()
    chapter_repository = providers.Dependency()
    book_lock = providers.Dependency()
    transaction = providers.Dependency()
    file_repository = providers.Dependency()
    book_opener = providers.Dependency()
    embedding_client = providers.Dependency()
    settings = providers.Dependency()

    enqueue_content_embeddings_use_case = providers.Factory(
        EnqueueContentEmbeddingsUseCase,
        content_source=content_source,
        batch_repo=job_batch_repository,
        queue_service=job_queue_service,
        book_repo=book_repository,
    )

    index_book_text_use_case = providers.Factory(
        IndexBookTextUseCase,
        store=text_index_store,
        chapter_repository=chapter_repository,
        book_lock=book_lock,
        transaction=transaction,
        file_repository=file_repository,
        book_opener=book_opener,
        client=embedding_client,
        settings=settings,
    )

    global_search_use_case = providers.Factory(
        GlobalSearchUseCase,
        ranked_search=ranked_search,
        books=book_list_query,
    )

    related_content_use_case = providers.Factory(
        RelatedContentUseCase,
        query=semantic_search_query,
        hydration=search_hydration_query,
    )
