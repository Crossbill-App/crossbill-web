from typing import Annotated

from fastapi import APIRouter, Depends, File, Query, UploadFile
from starlette import status

from src.application.library.commands.book_management.create_book_from_epub_use_case import (
    CreateBookFromEpubUseCase,
)
from src.application.library.commands.book_management.delete_book_use_case import (
    DeleteBookUseCase,
)
from src.application.library.commands.book_management.update_book_use_case import (
    UpdateBookUseCase,
)
from src.application.library.commands.book_management.update_reading_stage_use_case import (
    UpdateReadingStageUseCase,
)
from src.application.library.queries.book_details import (
    BookDetailsView,
    ChapterWithHighlightsView,
)
from src.application.library.queries.book_list import (
    BookListCriteria,
    BookSort,
    BookWithCountsView,
    SortOrder,
)
from src.application.library.queries.get_book_details_use_case import GetBookDetailsUseCase
from src.application.library.queries.get_books_with_counts_use_case import (
    GetBooksWithCountsUseCase,
)
from src.application.library.queries.get_recent_books_use_case import (
    GetRecentBooksUseCase,
)
from src.domain.identity import User
from src.domain.library.entities.book import ReadingStage
from src.infrastructure.common.di import inject_use_case
from src.infrastructure.common.schemas import CollectionResponse, PaginatedResponse
from src.infrastructure.identity.dependencies import get_current_user
from src.infrastructure.learning.schemas import Flashcard
from src.infrastructure.library.routers.epub_upload import read_epub_upload
from src.infrastructure.library.schemas import (
    BookWithHighlightCount,
)
from src.infrastructure.library.schemas.book_schemas import (
    Book,
    BookReadingStageUpdateRequest,
    BookUpdateRequest,
    ReadingStageFilter,
)
from src.infrastructure.reading.schemas import (
    BookDetails,
    ChapterInBook,
)
from src.infrastructure.reading.schemas.highlight_builders import build_highlight_schema
from src.infrastructure.tagging.schemas import TagGroupInBook, TagInBook

router = APIRouter(prefix="/books", tags=["books"])


def _build_chapter_schema(chapter: ChapterWithHighlightsView) -> ChapterInBook:
    """Build the ChapterInBook schema from the book-details read model."""
    return ChapterInBook(
        id=chapter.id,
        name=chapter.name,
        chapter_number=chapter.chapter_number,
        parent_id=chapter.parent_id,
        start_offset=chapter.start_offset.value,
        read_state=chapter.read_state.value,
        starred=chapter.starred,
        highlights=[build_highlight_schema(highlight) for highlight in chapter.highlights],
        created_at=chapter.created_at,
        updated_at=chapter.updated_at,
    )


def _build_book_with_counts_schema(view: BookWithCountsView) -> BookWithHighlightCount:
    """Build the list-row schema shared by the library and recent-books lists."""
    return BookWithHighlightCount(
        id=view.id,
        ereader_book_id=view.ereader_book_id,
        title=view.title,
        authors=view.authors,
        isbn=view.isbn,
        cover_file=view.cover_file,
        cover_blurhash=view.cover_blurhash,
        description=view.description,
        language=view.language,
        page_count=view.page_count,
        highlight_count=view.highlight_count,
        flashcard_count=view.flashcard_count,
        note_count=view.note_count,
        reading_stage=view.reading_stage.value if view.reading_stage else None,
        rating=view.rating,
        created_at=view.created_at,
        updated_at=view.updated_at,
        last_viewed=view.last_viewed,
        last_synced=view.last_synced,
    )


def _build_book_details_schema(view: BookDetailsView) -> BookDetails:
    """
    Build BookDetails Pydantic schema from the book-details read model.

    Args:
        view: BookDetailsView returned by the book-details query service

    Returns:
        BookDetails Pydantic schema
    """
    return BookDetails(
        id=view.id,
        ereader_book_id=view.ereader_book_id,
        title=view.title,
        authors=view.authors,
        isbn=view.isbn,
        cover_file=view.cover_file,
        cover_blurhash=view.cover_blurhash,
        description=view.description,
        language=view.language,
        page_count=view.page_count,
        reading_stage=view.reading_stage.value if view.reading_stage else None,
        rating=view.rating,
        review_at_session_start=view.review_at_session_start,
        tags=[
            TagInBook(
                id=tag.id,
                name=tag.name,
                tag_group_id=tag.tag_group_id,
            )
            for tag in view.tags
        ],
        tag_groups=[
            TagGroupInBook(
                id=group.id,
                name=group.name,
            )
            for group in view.tag_groups
        ],
        book_flashcards=[Flashcard.model_validate(f) for f in view.book_flashcards],
        chapters=[_build_chapter_schema(chapter) for chapter in view.chapters],
        highlight_count=view.highlight_count,
        latest_reading_offset=view.latest_reading_offset.value
        if view.latest_reading_offset
        else None,
        progress_percent=view.progress_percent,
        created_at=view.created_at,
        updated_at=view.updated_at,
        last_viewed=view.last_viewed,
    )


@router.get(
    "/",
    response_model=PaginatedResponse[BookWithHighlightCount],
    status_code=status.HTTP_200_OK,
)
async def get_books(
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetBooksWithCountsUseCase = Depends(
        inject_use_case(lambda c: c.library.get_books_with_counts_use_case)
    ),
    offset: int = Query(0, ge=0, description="Number of books to skip"),
    limit: int = Query(100, ge=1, le=1000, description="Maximum number of books to return"),
    only_with_flashcards: bool = Query(False, description="Return only books with flashcards"),
    search: str | None = Query(None, description="Search text to filter books by title or author"),
    reading_stage: list[ReadingStageFilter] = Query(
        [],
        description="Return only books at any of these reading stages; "
        "no_stage matches books with none set",
    ),
    sort: BookSort = Query(BookSort.TITLE, description="Field to order the books by"),
    order: SortOrder = Query(
        SortOrder.ASC,
        description="Direction of the order; books without the sorted field come last in both",
    ),
) -> PaginatedResponse[BookWithHighlightCount]:
    """
    Get all books with their highlight counts, sorted alphabetically by title by default.

    \f
    Args:
        use_case: GetBooksWithCountsUseCase injected via dependency container
        offset: Number of books to skip (for pagination)
        limit: Maximum number of books to return (for pagination)
        only_with_flashcards: Whether to return only books that have flashcards
        search: Optional search text to filter books by title or author
        reading_stage: Reading stages to keep; empty keeps every book
        sort: Field to order the books by
        order: Direction of the order

    Returns:
        PaginatedResponse with list of books and pagination info
    """
    page = await use_case.get_books_with_counts(
        user_id=current_user.id.value,
        offset=offset,
        limit=limit,
        criteria=BookListCriteria(
            include_only_with_flashcards=only_with_flashcards,
            search_text=search,
            reading_stages=[
                None if stage == "no_stage" else ReadingStage(stage) for stage in reading_stage
            ],
            sort=sort,
            order=order,
        ),
    )

    return PaginatedResponse[BookWithHighlightCount](
        items=[_build_book_with_counts_schema(book) for book in page.books],
        total=page.total,
        offset=offset,
        limit=limit,
    )


@router.post("/", response_model=Book, status_code=status.HTTP_201_CREATED)
async def create_book_from_epub(
    epub: Annotated[UploadFile, File(...)],
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: CreateBookFromEpubUseCase = Depends(
        inject_use_case(lambda c: c.library.create_book_from_epub_use_case)
    ),
) -> Book:
    """Create a book from an uploaded EPUB and store the file, in one call.

    The book gets the id the KOReader plugin computes, so the plugin's later sync
    lands on it; an EPUB whose book is already in the library answers 409.
    """
    content = read_epub_upload(epub)
    book = await use_case.create_book_from_epub(content, epub.filename, current_user.id)
    return Book(
        id=book.id.value,
        ereader_book_id=book.ereader_book_id,
        title=book.title,
        authors=book.authors,
        isbn=book.isbn,
        description=book.description,
        language=book.language,
        page_count=book.page_count,
        created_at=book.created_at,
        updated_at=book.updated_at,
        last_viewed=book.last_viewed,
    )


# Declared before "/{book_id}" so the literal path wins the match.
@router.get(
    "/recent",
    response_model=CollectionResponse[BookWithHighlightCount],
    status_code=status.HTTP_200_OK,
)
async def get_recent_books(
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetRecentBooksUseCase = Depends(
        inject_use_case(lambda c: c.library.get_recent_books_use_case)
    ),
    limit: int = Query(10, ge=1, le=50, description="Maximum number of books to return"),
) -> CollectionResponse[BookWithHighlightCount]:
    """
    Get the user's most recently touched books, with their counts.

    Returns books the user has opened or an e-reader has sent highlights or
    reading sessions for, ordered by the later of those two timestamps. A book
    that has been neither opened nor synced is left out.

    \f
    Args:
        use_case: GetRecentBooksUseCase injected via dependency container
        limit: Maximum number of books to return (default: 10, max: 50)

    Returns:
        CollectionResponse with list of recent books
    """
    books = await use_case.get_recent(current_user.id.value, limit)

    return CollectionResponse[BookWithHighlightCount](
        items=[_build_book_with_counts_schema(book) for book in books]
    )


@router.get("/{book_id}", response_model=BookDetails, status_code=status.HTTP_200_OK)
async def get_book_details(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: GetBookDetailsUseCase = Depends(
        inject_use_case(lambda c: c.library.get_book_details_use_case)
    ),
) -> BookDetails:
    """
    Get detailed information about a book including its chapters and highlights.

    \f
    Args:
        book_id: ID of the book to retrieve
        use_case: GetBookDetailsUseCase injected via dependency container

    Returns:
        BookDetails with chapters and their highlights

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    view = await use_case.get_book_details(book_id, current_user.id.value)
    return _build_book_details_schema(view)


@router.put("/{book_id}/reading-stage", status_code=status.HTTP_204_NO_CONTENT)
async def update_reading_stage(
    book_id: int,
    request: BookReadingStageUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: UpdateReadingStageUseCase = Depends(
        inject_use_case(lambda c: c.library.update_reading_stage_use_case)
    ),
) -> None:
    """Set or clear the manual reading stage on a book."""
    await use_case.update_reading_stage(
        book_id=book_id,
        user_id=current_user.id.value,
        reading_stage=request.reading_stage,
    )


@router.patch("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def update_book(
    book_id: int,
    request: BookUpdateRequest,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: UpdateBookUseCase = Depends(
        inject_use_case(lambda c: c.library.update_book_use_case)
    ),
) -> None:
    """Apply the reader's edits to a book.

    Partial by contract: only fields present in the request body are applied.

    \f
    This reads `model_fields_set` rather than the parsed values, because an
    absent field and an explicit null are applied differently.
    """
    if "description" in request.model_fields_set:
        await use_case.update_description(
            book_id=book_id,
            user_id=current_user.id.value,
            description=request.description,
        )
    if "review_at_session_start" in request.model_fields_set:
        await use_case.set_review_at_session_start(
            book_id=book_id,
            user_id=current_user.id.value,
            enabled=bool(request.review_at_session_start),
        )
    if "rating" in request.model_fields_set:
        await use_case.set_rating(
            book_id=book_id,
            user_id=current_user.id.value,
            rating=request.rating,
        )


@router.delete("/{book_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_book(
    book_id: int,
    current_user: Annotated[User, Depends(get_current_user)],
    use_case: DeleteBookUseCase = Depends(
        inject_use_case(lambda c: c.library.delete_book_use_case)
    ),
) -> None:
    """
    Delete a book and all its contents (hard delete).

    This will permanently delete the book, all its chapters, all its highlights,
    and its stored EPUB and cover. A highlight Push for the book answers 404
    until its EPUB is uploaded again.

    \f
    Args:
        book_id: ID of the book to delete
        use_case: DeleteBookUseCase injected via dependency container

    Raises:
        BookNotFoundError: If the book is not found (answers 404)
    """
    await use_case.delete_book(book_id, current_user.id.value)
