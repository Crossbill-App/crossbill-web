from dependency_injector import containers, providers

from src.application.library.commands.book_files.epub_deletion_use_case import (
    EpubDeletionUseCase,
)
from src.application.library.commands.book_files.recompute_book_offsets_use_case import (
    RecomputeBookOffsetsUseCase,
)
from src.application.library.commands.book_management.create_book_from_epub_use_case import (
    CreateBookFromEpubUseCase,
)
from src.application.library.commands.book_management.delete_book_use_case import (
    DeleteBookUseCase,
)
from src.application.library.commands.book_management.mark_book_viewed_use_case import (
    MarkBookViewedUseCase,
)
from src.application.library.commands.book_management.update_book_use_case import (
    UpdateBookUseCase,
)
from src.application.library.commands.book_management.update_reading_stage_use_case import (
    UpdateReadingStageUseCase,
)
from src.application.library.commands.chapters.star_chapter_use_case import StarChapterUseCase
from src.application.library.queries.get_book_details_use_case import GetBookDetailsUseCase
from src.application.library.queries.get_books_with_counts_use_case import (
    GetBooksWithCountsUseCase,
)
from src.application.library.queries.get_ereader_metadata_use_case import (
    GetEreaderMetadataUseCase,
)
from src.application.library.queries.get_recent_books_use_case import (
    GetRecentBooksUseCase,
)


class LibraryContainer(containers.DeclarativeContainer):
    """Library module use cases and read models."""

    # Dependencies from shared
    book_repository = providers.Dependency()
    chapter_repository = providers.Dependency()
    file_repository = providers.Dependency()
    epub_parser = providers.Dependency()
    book_opener = providers.Dependency()
    cover_image_service = providers.Dependency()
    book_offsets_store = providers.Dependency()
    book_lock = providers.Dependency()
    transaction = providers.Dependency()
    text_index_enqueuer = providers.Dependency()

    # Read models: the query adapters (port implementations) plus the read use
    # cases that routers call, mirroring how commands are exposed.
    book_details_query = providers.Dependency()
    book_list_query = providers.Dependency()

    # Book files
    epub_deletion_use_case = providers.Factory(
        EpubDeletionUseCase,
        file_repository=file_repository,
    )
    recompute_book_offsets_use_case = providers.Factory(
        RecomputeBookOffsetsUseCase,
        store=book_offsets_store,
        book_lock=book_lock,
        transaction=transaction,
        file_repository=file_repository,
        book_opener=book_opener,
    )

    # Book management
    create_book_from_epub_use_case = providers.Factory(
        CreateBookFromEpubUseCase,
        book_repository=book_repository,
        chapter_repository=chapter_repository,
        epub_parser=epub_parser,
        file_repository=file_repository,
        cover_image_service=cover_image_service,
        book_opener=book_opener,
        text_index_enqueuer=text_index_enqueuer,
    )
    mark_book_viewed_use_case = providers.Factory(
        MarkBookViewedUseCase,
        book_repository=book_repository,
    )
    delete_book_use_case = providers.Factory(
        DeleteBookUseCase,
        book_repository=book_repository,
        epub_deletion_use_case=epub_deletion_use_case,
    )
    update_reading_stage_use_case = providers.Factory(
        UpdateReadingStageUseCase,
        book_repository=book_repository,
    )
    update_book_use_case = providers.Factory(
        UpdateBookUseCase,
        book_repository=book_repository,
    )

    # Chapters
    star_chapter_use_case = providers.Factory(
        StarChapterUseCase,
        chapter_repository=chapter_repository,
    )

    # Read models
    get_book_details_use_case = providers.Factory(
        GetBookDetailsUseCase,
        mark_book_viewed_use_case=mark_book_viewed_use_case,
        book_details_query=book_details_query,
    )
    get_books_with_counts_use_case = providers.Factory(
        GetBooksWithCountsUseCase,
        book_list_query=book_list_query,
    )
    get_recent_books_use_case = providers.Factory(
        GetRecentBooksUseCase,
        book_list_query=book_list_query,
    )
    get_ereader_metadata_use_case = providers.Factory(
        GetEreaderMetadataUseCase,
        book_repository=book_repository,
    )
