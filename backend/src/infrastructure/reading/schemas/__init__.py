"""Reading context schemas."""

from src.infrastructure.reading.schemas.book_statistics_schemas import (
    BookActivity,
    BookActivityDay,
    BookReadingStatistics,
)
from src.infrastructure.reading.schemas.bookmark_schemas import (
    Bookmark,
    BookmarkBase,
    BookmarkCreateRequest,
)
from src.infrastructure.reading.schemas.highlight_schemas import (
    BookDetails,
    BookHighlightSearchResponse,
    ChapterInBook,
    ChapterWithHighlights,
    Highlight,
    HighlightBase,
    HighlightColorChange,
    HighlightColorLabel,
    HighlightDeleteRequest,
    HighlightDeleteResponse,
    HighlightLabel,
    HighlightLabelInBook,
    HighlightLabelSet,
    HighlightPushItem,
    HighlightPushRequest,
    HighlightPushResponse,
    HighlightResponseBase,
)
from src.infrastructure.reading.schemas.library_reading_activity_schemas import (
    ActivityBook,
    LibraryActivity,
    LibraryActivityDay,
    LibraryReadingActivityResponse,
    LibraryStatistics,
)
from src.infrastructure.reading.schemas.reading_session_schemas import (
    ReadingSession,
    ReadingSessionPushItem,
    ReadingSessionPushRequest,
    ReadingSessionPushResponse,
    StandardPageRange,
)
from src.infrastructure.reading.schemas.recent_capture_schemas import RecentCapture

__all__ = [
    "ActivityBook",
    "BookActivity",
    "BookActivityDay",
    "BookDetails",
    "BookHighlightSearchResponse",
    "BookReadingStatistics",
    "Bookmark",
    "BookmarkBase",
    "BookmarkCreateRequest",
    "ChapterInBook",
    "ChapterWithHighlights",
    "Highlight",
    "HighlightBase",
    "HighlightColorChange",
    "HighlightColorLabel",
    "HighlightDeleteRequest",
    "HighlightDeleteResponse",
    "HighlightLabel",
    "HighlightLabelInBook",
    "HighlightLabelSet",
    "HighlightPushItem",
    "HighlightPushRequest",
    "HighlightPushResponse",
    "HighlightResponseBase",
    "LibraryActivity",
    "LibraryActivityDay",
    "LibraryReadingActivityResponse",
    "LibraryStatistics",
    "ReadingSession",
    "ReadingSessionPushItem",
    "ReadingSessionPushRequest",
    "ReadingSessionPushResponse",
    "RecentCapture",
    "StandardPageRange",
]
