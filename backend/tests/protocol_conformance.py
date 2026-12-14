"""Static protocol-conformance checks. Nothing here runs.

Pyright type-checks this module, so a concrete repository drifting out of its
protocol (a renamed parameter, a changed return type) fails `uv run pyright`
immediately instead of surfacing in whichever test first passes the concrete
class to a typed constructor. Pytest does not collect this file (no `test_`
prefix). When adding a repository or query adapter, add its pair here.
"""

from sqlalchemy.ext.asyncio import AsyncSession

from src.application.ai.protocols.ai_usage_repository import AIUsageRepositoryProtocol
from src.application.common.transaction import Transaction
from src.application.identity.protocols.refresh_token_repository import (
    RefreshTokenRepositoryProtocol,
)
from src.application.identity.protocols.token_service import TokenServiceProtocol
from src.application.identity.protocols.user_repository import UserRepositoryProtocol
from src.application.jobs.protocols.job_batch_repository import JobBatchRepositoryProtocol
from src.application.jobs.protocols.job_queue_service import JobQueueServiceProtocol
from src.application.jobs.queries.job_batch import JobBatchQueryProtocol
from src.application.learning.protocols.ai_chat_session_repository import (
    AIChatSessionRepositoryProtocol,
)
from src.application.learning.protocols.ai_discussion_service import AIDiscussionServiceProtocol
from src.application.learning.protocols.ai_flashcard_service import AIFlashcardServiceProtocol
from src.application.learning.protocols.ai_quiz_service import AIQuizServiceProtocol
from src.application.learning.protocols.flashcard_repository import FlashcardRepositoryProtocol
from src.application.learning.queries.book_flashcards import BookFlashcardQueryProtocol
from src.application.library.protocols.book_locations_service import BookLocationsServiceProtocol
from src.application.library.protocols.book_offsets_store import BookOffsetsStoreProtocol
from src.application.library.protocols.book_repository import BookRepositoryProtocol
from src.application.library.protocols.chapter_repository import ChapterRepositoryProtocol
from src.application.library.protocols.epub_parser import EpubParserProtocol
from src.application.library.protocols.file_repository import FileRepositoryProtocol
from src.application.library.queries.book_details import BookDetailsQueryProtocol
from src.application.library.queries.book_list import BookListQueryProtocol
from src.application.notes.protocols.note_repository import NoteRepositoryProtocol
from src.application.notes.queries.note_with_links import NoteQueryProtocol
from src.application.reading.protocols.ai_digest_service import AIDigestServiceProtocol
from src.application.reading.protocols.bookmark_repository import BookmarkRepositoryProtocol
from src.application.reading.protocols.chapter_digest_repository import (
    ChapterDigestRepositoryProtocol,
)
from src.application.reading.protocols.highlight_label_repository import (
    HighlightLabelRepositoryProtocol,
)
from src.application.reading.protocols.highlight_store import HighlightStoreProtocol
from src.application.reading.protocols.reading_session_store import ReadingSessionStoreProtocol
from src.application.reading.queries.book_statistics import BookStatisticsQueryProtocol
from src.application.reading.queries.bookmarks import BookmarkQueryProtocol
from src.application.reading.queries.chapter_coverage import ChapterCoverageQueryProtocol
from src.application.reading.queries.ereader_digest import EreaderDigestQueryProtocol
from src.application.reading.queries.highlight import HighlightQueryProtocol
from src.application.reading.queries.highlight_labels import HighlightLabelQueryProtocol
from src.application.reading.queries.highlight_search import HighlightSearchQueryProtocol
from src.application.reading.queries.library_reading_activity import (
    LibraryReadingActivityQueryProtocol,
)
from src.application.reading.queries.reading_sessions import ReadingSessionQueryProtocol
from src.application.reading.services.label_resolution_service import LabelResolutionService
from src.application.reflection.protocols.book_reflection_repository import (
    BookReflectionRepositoryProtocol,
)
from src.application.semantic.protocols.embedding_client import EmbeddingClientProtocol
from src.application.tagging.protocols.tag_store import TagStoreProtocol
from src.application.web_reader.protocols.book_lock import BookLockProtocol
from src.application.web_reader.protocols.readium_book_locations import (
    ReadiumBookLocationsServiceProtocol,
)
from src.application.web_reader.protocols.web_reading_position_store import (
    WebReadingPositionStoreProtocol,
)
from src.domain.reading.services.library_reading_activity_calculator import (
    LibraryReadingActivityCalculator,
)
from src.domain.reading.services.library_reading_statistics_calculator import (
    LibraryReadingStatisticsCalculator,
)
from src.domain.reading.services.reading_activity_calculator import ReadingActivityCalculator
from src.domain.reading.services.reading_statistics_calculator import ReadingStatisticsCalculator
from src.infrastructure.ai.ai_service import AIService
from src.infrastructure.ai.repositories.ai_usage_repository import AIUsageRepository
from src.infrastructure.common.transaction import SqlAlchemyTransaction
from src.infrastructure.identity.repositories.refresh_token_repository import (
    RefreshTokenRepository,
)
from src.infrastructure.identity.repositories.user_repository import UserRepository
from src.infrastructure.identity.services.token_service_adapter import TokenServiceAdapter
from src.infrastructure.jobs.queries.job_batch_query import JobBatchQuery
from src.infrastructure.jobs.repositories.job_batch_repository import JobBatchRepository
from src.infrastructure.learning.queries.book_flashcard_query import BookFlashcardQuery
from src.infrastructure.learning.repositories.ai_chat_session_repository import (
    AIChatSessionRepository,
)
from src.infrastructure.learning.repositories.flashcard_repository import FlashcardRepository
from src.infrastructure.library.queries.book_details_query import BookDetailsQuery
from src.infrastructure.library.queries.book_list_query import BookListQuery
from src.infrastructure.library.repositories import BookOffsetsStore, BookRepository
from src.infrastructure.library.repositories.chapter_repository import ChapterRepository
from src.infrastructure.library.services import epub_parser
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocationsService,
)
from src.infrastructure.notes.queries.note_query import NoteQuery
from src.infrastructure.notes.repositories.note_repository import NoteRepository
from src.infrastructure.reading.queries.book_statistics_query import BookStatisticsQuery
from src.infrastructure.reading.queries.bookmark_query import BookmarkQuery
from src.infrastructure.reading.queries.chapter_coverage_query import ChapterCoverageQuery
from src.infrastructure.reading.queries.ereader_digest_query import EreaderDigestQuery
from src.infrastructure.reading.queries.highlight_label_query import HighlightLabelQuery
from src.infrastructure.reading.queries.highlight_query import HighlightQuery
from src.infrastructure.reading.queries.highlight_search_query import HighlightSearchQuery
from src.infrastructure.reading.queries.library_reading_activity_query import (
    LibraryReadingActivityQuery,
)
from src.infrastructure.reading.queries.reading_session_query import ReadingSessionQuery
from src.infrastructure.reading.repositories import (
    BookmarkRepository,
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
from src.infrastructure.tagging.repositories import TagStore
from src.infrastructure.web_reader.repositories.book_row_lock import BookRowLock
from src.infrastructure.web_reader.repositories.web_reading_position_store import (
    WebReadingPositionStore,
)
from src.infrastructure.web_reader.services.crossbill_location_readium_book_locations_service import (
    CrossbillLocationReadiumBookLocationsService,
)
from tests.fakes import (
    FakeChapterText,
    FakeEmbeddingClient,
    FakeJobQueue,
    ObservedBookLocations,
    ObservedReadiumBookLocations,
    StubFileRepository,
)


def repositories_satisfy_their_protocols(
    db: AsyncSession,
    label_resolution_service: LabelResolutionService,
) -> None:
    _transaction: Transaction = SqlAlchemyTransaction(db)
    _user: UserRepositoryProtocol = UserRepository(db)
    _refresh_token: RefreshTokenRepositoryProtocol = RefreshTokenRepository(db)
    _token_service: TokenServiceProtocol = TokenServiceAdapter()
    _epub_parser: EpubParserProtocol = epub_parser
    _book_locations: BookLocationsServiceProtocol = CrossbillLocationBookLocationsService()
    _readium_book_locations: ReadiumBookLocationsServiceProtocol = (
        CrossbillLocationReadiumBookLocationsService()
    )
    _book: BookRepositoryProtocol = BookRepository(db)
    _chapter: ChapterRepositoryProtocol = ChapterRepository(db)
    _book_offsets_store: BookOffsetsStoreProtocol = BookOffsetsStore(db)
    _bookmark: BookmarkRepositoryProtocol = BookmarkRepository(db)
    _highlight_store: HighlightStoreProtocol = HighlightStore(db)
    _highlight_label: HighlightLabelRepositoryProtocol = HighlightLabelRepository(db)
    _reading_session_store: ReadingSessionStoreProtocol = ReadingSessionStore(db)
    _chapter_digest: ChapterDigestRepositoryProtocol = ChapterDigestRepository(db)
    _tag: TagStoreProtocol = TagStore(db)
    _note: NoteRepositoryProtocol = NoteRepository(db)
    _flashcard: FlashcardRepositoryProtocol = FlashcardRepository(db)
    _ai_chat_session: AIChatSessionRepositoryProtocol = AIChatSessionRepository(db)
    _job_batch: JobBatchRepositoryProtocol = JobBatchRepository(db)
    _book_reflection: BookReflectionRepositoryProtocol = BookReflectionRepository(db)
    _chapter_coverage_view: ChapterCoverageQueryProtocol = ChapterCoverageQuery(db)
    _book_details: BookDetailsQueryProtocol = BookDetailsQuery(
        db,
        label_resolution_service,
        _chapter_coverage_view,
    )
    _book_list_view: BookListQueryProtocol = BookListQuery(db)
    _job_batch_view: JobBatchQueryProtocol = JobBatchQuery(db)
    _note_view: NoteQueryProtocol = NoteQuery(db)
    _book_flashcards_view: BookFlashcardQueryProtocol = BookFlashcardQuery(
        db, label_resolution_service
    )
    _bookmarks_view: BookmarkQueryProtocol = BookmarkQuery(db)
    _ereader_digest_view: EreaderDigestQueryProtocol = EreaderDigestQuery(db)
    _highlight_labels_view: HighlightLabelQueryProtocol = HighlightLabelQuery(db)
    _highlight_view: HighlightQueryProtocol = HighlightQuery(db, label_resolution_service)
    _highlight_search_view: HighlightSearchQueryProtocol = HighlightSearchQuery(
        db, label_resolution_service
    )
    _reading_sessions_view: ReadingSessionQueryProtocol = ReadingSessionQuery(
        db, label_resolution_service
    )
    _book_statistics_view: BookStatisticsQueryProtocol = BookStatisticsQuery(
        db, ReadingStatisticsCalculator(activity_calculator=ReadingActivityCalculator())
    )
    _library_activity_view: LibraryReadingActivityQueryProtocol = LibraryReadingActivityQuery(
        db,
        LibraryReadingActivityCalculator(activity_calculator=ReadingActivityCalculator()),
        LibraryReadingStatisticsCalculator(),
    )
    _web_reading_position: WebReadingPositionStoreProtocol = WebReadingPositionStore(db)
    _book_lock: BookLockProtocol = BookRowLock(db)


def ai_service_satisfies_its_protocols(db: AsyncSession) -> None:
    """``AIService`` implements four protocols and is wired through none of them."""
    _usage: AIUsageRepositoryProtocol = AIUsageRepository(db=db)
    service = AIService(usage_repository=AIUsageRepository(db=db))
    _digest: AIDigestServiceProtocol = service
    _quiz: AIQuizServiceProtocol = service
    _discussion: AIDiscussionServiceProtocol = service
    _flashcards: AIFlashcardServiceProtocol = service


def fakes_satisfy_their_protocols() -> None:
    _queue: JobQueueServiceProtocol = FakeJobQueue()
    _embeddings: EmbeddingClientProtocol = FakeEmbeddingClient()
    _chapter_text: BookLocationsServiceProtocol = FakeChapterText()
    _observed: BookLocationsServiceProtocol = ObservedBookLocations()
    _observed_readium: ReadiumBookLocationsServiceProtocol = ObservedReadiumBookLocations()
    _files: FileRepositoryProtocol = StubFileRepository()
