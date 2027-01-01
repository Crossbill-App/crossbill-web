"""Pytest configuration and fixtures."""

import asyncio
import logging
import os
import uuid

# Settings are constructed at import time in src.main, so env vars that feed
# the Settings validator must be set before any src.* imports below.
os.environ.setdefault("TESTING", "1")
os.environ.setdefault("ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("SECRET_KEY", "test-secret-key-at-least-32-bytes-long")
os.environ.setdefault(
    "REFRESH_TOKEN_SECRET_KEY",
    "test-refresh-token-secret-key-at-least-32-bytes-long",
)
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")

from collections.abc import AsyncGenerator, Awaitable, Callable, Generator, Iterator
from contextlib import contextmanager
from datetime import UTC, date, timedelta
from datetime import datetime as dt
from pathlib import Path
from typing import Any

import pytest
from ebooklib import epub
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy import event, func, select
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import StaticPool
from starlette.status import HTTP_200_OK

from src.config import get_settings
from src.containers import container
from src.database import Base, get_db
from src.domain.common.value_objects import (
    CharacterOffset,
    CharacterRange,
    ContentHash,
    Placement,
    XPointRange,
)
from src.domain.common.value_objects.ids import UserId
from src.domain.identity.entities.user import User as DomainUser
from src.domain.learning.entities.ai_chat_session import AIChatSessionKind
from src.domain.reading.entities.highlight import Highlight as DomainHighlight
from src.domain.reading.services.read_text import (
    READING_SPEED_CHARACTERS_PER_SECOND,
    STANDARD_PAGE_CHARACTERS,
)
from src.infrastructure.common.client_version import (
    CLIENT_VERSION_HEADER,
    CLIENT_VERSION_REQUIREMENTS,
    KOREADER_PLUGIN,
    format_version,
)
from src.infrastructure.identity.dependencies import (
    AuthenticatedCaller,
    get_authenticated_caller,
    get_current_user,
)
from src.infrastructure.identity.services.token_service import ACCESS_TOKEN_EXPIRE_MINUTES
from src.infrastructure.learning.services.fsrs_review_scheduler import FsrsReviewScheduler
from src.infrastructure.library.repositories import file_repository
from src.infrastructure.library.services.crossbill_location_book_opener import (
    CrossbillLocationBookOpener,
)
from src.infrastructure.reading.orm.range_columns import range_values
from src.infrastructure.reading.routers.reader_clock import reader_now, reader_today
from src.infrastructure.reading.schemas.ereader_highlight_schemas import (
    KOREADER_DATETIME_FORMAT,
)
from src.infrastructure.web_reader.dependencies import get_publication_reader
from src.main import app
from src.models import (
    Book,
    Chapter,
    ChapterDigestQuestion,
    Flashcard,
    Highlight,
    Note,
    PageView,
    ReadingSession,
    Tag,
    TagGroup,
    User,
)
from src.models import (
    HighlightLabel as HighlightLabelModel,
)
from tests.ai_helpers import (
    FakeAgent,
    ScriptedModel,
    digest_output,
    flashcard_output,
    stored_ai_chat_session,
)
from tests.fakes import (
    Breaks,
    FakeChapterContent,
    FakeEmbeddingClient,
    FakeJobQueue,
    ObservedReadiumBookOpener,
    StubFileRepository,
)

OTHER_USER_ID = 2
# The body of every 400 a domain rule answers.
BAD_REQUEST_BODY = {"error": "bad_request", "message": "The request could not be processed."}

logging.getLogger("aiosqlite").setLevel(logging.WARNING)


@contextmanager
def recorded_statements(db_session: AsyncSession) -> Generator[list[str]]:
    """The SQL statements the session's engine runs inside the block."""
    statements: list[str] = []

    def record(_conn: object, _cursor: object, statement: str, *_: object) -> None:
        statements.append(statement)

    engine = db_session.get_bind()
    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


def build_test_epub(path: Path, cover: bytes | None = None) -> bytes:
    """Write a one-chapter EPUB to path and return its bytes.

    The single paragraph is "Some content.", reachable at the xpoint
    "/body/DocFragment[2]/body/p[1]/text().0". A ``cover`` is PNG bytes.
    """
    book = epub.EpubBook()
    book.set_identifier("upload-test-epub")
    book.set_title("Uploaded Book")
    book.set_language("en")
    if cover is not None:
        book.set_cover("cover.png", cover, create_page=False)

    chapter = epub.EpubHtml(title="Chapter 1", file_name="chap01.xhtml", lang="en")
    chapter.content = "<h1>Chapter 1</h1><p>Some content.</p>"
    book.add_item(chapter)
    book.toc = [epub.Link("chap01.xhtml", "Chapter 1", "chap01")]
    book.add_item(epub.EpubNcx())
    book.add_item(epub.EpubNav())
    book.spine = ["nav", chapter]

    epub.write_epub(str(path), book)
    return path.read_bytes()


@pytest.fixture
def epub_bytes(tmp_path: Path) -> bytes:
    return build_test_epub(tmp_path / "upload.epub")


MINIMAL_EPUB = (Path(__file__).parent / "fixtures" / "minimal.epub").read_bytes()
MINIMAL_EPUB_TEXT = CharacterRange(CharacterOffset(0), CharacterOffset(272))
OFFSETS_VERSION = CrossbillLocationBookOpener.offsets_version


def stored_files(directory: Path) -> list[Path]:
    return list(directory.iterdir()) if directory.exists() else []


@pytest.fixture
def storage_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Point EPUB and cover storage at a temp directory, returning the EPUB one."""
    epubs_dir = tmp_path / "epubs"
    monkeypatch.setattr(file_repository, "EPUBS_DIR", epubs_dir)
    monkeypatch.setattr(file_repository, "BOOK_COVERS_DIR", tmp_path / "covers")
    return epubs_dir


TEST_BOOK_LENGTH = CharacterOffset(10_000)


def book_row(epub_file: str | None = None, **columns: Any) -> Book:  # noqa: ANN401
    """A book row ``TEST_BOOK_LENGTH`` characters long, naming an EPUB file of its own,
    unless the arguments say otherwise. Storage holds no such file: see ``store_epub``."""
    return Book(
        epub_file=epub_file or f"{uuid.uuid4()}.epub",
        **({"total_characters": TEST_BOOK_LENGTH} | columns),
    )


async def create_test_book(
    db_session: AsyncSession,
    user_id: int,
    title: str,
    authors: str | None = None,
    isbn: str | None = None,
    description: str | None = None,
    language: str | None = None,
    page_count: int | None = None,
    ereader_book_id: str | None = None,
    epub_file: str | None = None,
) -> Book:
    """Save a ``book_row``."""
    book = book_row(
        user_id=user_id,
        title=title,
        authors=authors,
        isbn=isbn,
        description=description,
        language=language,
        page_count=page_count,
        ereader_book_id=ereader_book_id,
        epub_file=epub_file,
    )
    db_session.add(book)
    await db_session.commit()
    await db_session.refresh(book)
    return book


async def store_epub(
    db_session: AsyncSession,
    book: Book,
    storage_dir: Path,
    content: bytes,
    filename: str = "book.epub",
) -> None:
    """Attach an EPUB to a book, both on disk and on the row that names it."""
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / filename).write_bytes(content)
    book.epub_file = filename
    await db_session.commit()


async def attach_minimal_epub(db_session: AsyncSession, book: Book, storage_dir: Path) -> Book:
    """Store ``minimal.epub`` as the book's EPUB, as the e-reader uploads one before it syncs."""
    await store_epub(db_session, book, storage_dir, MINIMAL_EPUB, f"book-{book.id}.epub")
    return book


@pytest.fixture
async def readable_book(db_session: AsyncSession, test_book: Book, storage_dir: Path) -> Book:
    """``test_book`` with ``minimal.epub`` stored as its EPUB."""
    return await attach_minimal_epub(db_session, test_book, storage_dir)


EREADER_BOOK_ID = "locator-client-book"


async def upload_epub(plugin_client: AsyncClient, content: bytes = MINIMAL_EPUB) -> int:
    """Upload an EPUB as the e-reader does, returning the id of the book it is stored on."""
    response = await plugin_client.post(
        "/api/v1/ereader/books",
        files={"epub": ("book.epub", content, "application/epub+zip")},
        data={"ereader_book_id": EREADER_BOOK_ID},
    )
    assert response.status_code == HTTP_200_OK, response.text
    return response.json()["book_id"]


@pytest.fixture
async def uploaded_book_id(plugin_client: AsyncClient, storage_dir: Path) -> int:
    """A book the e-reader created by uploading ``minimal.epub``."""
    return await upload_epub(plugin_client)


MINIMUM_READING_TIME_SECONDS = get_settings().MINIMUM_READING_TIME_SECONDS
BOOK_START_XPOINT = "/body/DocFragment[1]/body"
NO_TEXT = CharacterRange(CharacterOffset(0), CharacterOffset(0))


def chapter_row(**columns: Any) -> Chapter:  # noqa: ANN401
    """The first chapter of its book, at its start with no text, unless columns say otherwise."""
    place = {
        "chapter_number": 1,
        "start_xpoint": BOOK_START_XPOINT,
        "start_offset": NO_TEXT.start,
        "end_offset": NO_TEXT.end,
    }
    return Chapter(**(place | columns))


async def create_test_chapter(
    db_session: AsyncSession,
    book: Book,
    name: str,
    chapter_number: int | None = None,
    parent_id: int | None = None,
    offsets: CharacterRange = NO_TEXT,
) -> Chapter:
    """Attach a chapter to a book, after its last chapter unless given a number."""
    if chapter_number is None:
        last = await db_session.scalar(
            select(func.max(Chapter.chapter_number)).where(Chapter.book_id == book.id)
        )
        chapter_number = (last or 0) + 1
    chapter = chapter_row(
        book_id=book.id,
        name=name,
        chapter_number=chapter_number,
        parent_id=parent_id,
        start_offset=offsets.start,
        end_offset=offsets.end,
    )
    db_session.add(chapter)
    await db_session.commit()
    await db_session.refresh(chapter)
    return chapter


def digest_question_rows(*entries: dict[str, str]) -> list[ChapterDigestQuestion]:
    """A digest's question rows, in order, from their ``question``, ``answer`` and ``user_answer``."""
    return [
        ChapterDigestQuestion(position=i, created_at=dt.now(UTC), **entry)
        for i, entry in enumerate(entries)
    ]


FIRST_TEN_CHARACTERS_START_XPOINT = "/body/DocFragment[1]/body/p[1]/text().0"
FIRST_TEN_CHARACTERS_END_XPOINT = "/body/DocFragment[1]/body/p[1]/text().10"
FIRST_TEN_CHARACTERS = CharacterRange(CharacterOffset(0), CharacterOffset(10))
FIRST_TEN_CHARACTERS_PLACEMENT = Placement(
    XPointRange.parse(FIRST_TEN_CHARACTERS_START_XPOINT, FIRST_TEN_CHARACTERS_END_XPOINT),
    FIRST_TEN_CHARACTERS,
)
FIRST_TEN_CHARACTERS_RANGE = range_values(FIRST_TEN_CHARACTERS_PLACEMENT)


def device_datetime(value: str) -> dt:
    """Parse a KOReader timestamp, the way the Push boundary does.

    Tests read better writing the device's own format, but the column and every
    layer above it now hold a real datetime.

    Naive on purpose: the device sends no offset, so there is none to parse.
    """
    return dt.strptime(value, KOREADER_DATETIME_FORMAT)  # noqa: DTZ007


async def create_test_highlight(
    db_session: AsyncSession,
    book: Book,
    user_id: int,
    text: str,
    datetime_str: str,
    chapter_id: int | None = None,
    deleted_at: dt | None = None,
    withheld_at: dt | None = None,
    start_xpoint: str = FIRST_TEN_CHARACTERS_START_XPOINT,
    end_xpoint: str = FIRST_TEN_CHARACTERS_END_XPOINT,
    color: str = "gray",
    drawing_style: str = "lighten",
    offsets: CharacterRange = FIRST_TEN_CHARACTERS,
) -> Highlight:
    """Create a test highlight carrying the content hash the entity gives its text."""
    content_hash = DomainHighlight.content_hash_of(text).value

    highlight = Highlight(
        book_id=book.id,
        user_id=user_id,
        chapter_id=chapter_id,
        text=text,
        start_xpoint=start_xpoint,
        end_xpoint=end_xpoint,
        datetime=device_datetime(datetime_str),
        content_hash=content_hash,
        deleted_at=deleted_at,
        withheld_at=withheld_at,
        color=color,
        drawing_style=drawing_style,
        start_offset=offsets.start,
        end_offset=offsets.end,
    )
    db_session.add(highlight)
    await db_session.commit()
    await db_session.refresh(highlight)
    return highlight


async def create_test_flashcard(
    db_session: AsyncSession,
    book: Book,
    question: str = "Test question",
    answer: str = "Test answer",
    **fields: object,
) -> Flashcard:
    """Create a flashcard owned by the book's owner; ``fields`` sets any other column."""
    flashcard = Flashcard(
        user_id=book.user_id, book_id=book.id, question=question, answer=answer, **fields
    )
    db_session.add(flashcard)
    await db_session.commit()
    await db_session.refresh(flashcard)
    return flashcard


async def plant_highlight(
    db_session: AsyncSession,
    book: Book,
    text: str,
    *,
    deleted: bool = False,
    chapter_id: int | None = None,
    offsets: CharacterRange = FIRST_TEN_CHARACTERS,
) -> Highlight:
    """A highlight owned by the book's owner, deleted if asked."""
    return await create_test_highlight(
        db_session,
        book,
        book.user_id,
        text=text,
        datetime_str="2024-01-15 14:30:22",
        chapter_id=chapter_id,
        deleted_at=dt.now(UTC) if deleted else None,
        offsets=offsets,
    )


async def plant_note(
    db_session: AsyncSession,
    book: Book,
    title: str,
    body: str = "",
    *,
    kind: str | None = None,
    chapters: list[Chapter] | None = None,
    updated_at: dt | None = None,
) -> Note:
    """A note owned by the book's owner and linked to it."""
    note = Note(
        user_id=book.user_id,
        title=title,
        body=body,
        kind=kind,
        books=[book],
        chapters=chapters or [],
        updated_at=updated_at or dt.now(UTC),
    )
    db_session.add(note)
    await db_session.commit()
    await db_session.refresh(note)
    return note


async def create_test_reading_session(
    db_session: AsyncSession,
    book: Book,
    user_id: int,
    start_time: dt,
    minutes: int = 20,
    stop_xpoint: str = BOOK_START_XPOINT,
    device_id: str = "test-device",
    stop_offset: int = 0,
) -> ReadingSession:
    """Record a reading session that ran ``minutes`` from ``start_time`` and stopped at
    ``stop_xpoint``, which is the book's start unless told otherwise.

    The content hash only has to be unique per user, so it is derived from what
    already distinguishes one test session from another.
    """
    session = ReadingSession(
        user_id=user_id,
        book_id=book.id,
        start_time=start_time,
        end_time=start_time + timedelta(minutes=minutes),
        stop_xpoint=stop_xpoint,
        stop_offset=CharacterOffset(stop_offset),
        device_id=device_id,
        content_hash=ContentHash.compute(
            f"{start_time.isoformat()}-{book.id}-{user_id}-{device_id}"
        ).value,
    )
    db_session.add(session)
    await db_session.commit()
    await db_session.refresh(session)
    return session


async def create_test_page_view(
    db_session: AsyncSession,
    session: ReadingSession,
    start: int,
    end: int,
    seconds: float | None = None,
) -> None:
    """Record a Page View of characters ``[start, end)``, on screen ``seconds``.

    Without ``seconds`` it stays exactly long enough to read.
    """
    if seconds is None:
        seconds = (end - start) / READING_SPEED_CHARACTERS_PER_SECOND
    db_session.add(
        PageView(
            reading_session_id=session.id,
            start_xpoint="/body/DocFragment[1]/body/p[1]/text().0",
            end_xpoint="/body/DocFragment[1]/body/p[2]/text().0",
            start_offset=CharacterOffset(start),
            end_offset=CharacterOffset(end),
            shown_at=session.start_time,
            duration_ms=round(seconds * 1000),
        )
    )
    await db_session.commit()


async def create_paged_reading_session(
    db_session: AsyncSession, book: Book, user_id: int, start_time: dt, pages: int
) -> ReadingSession:
    """Record a 20-minute session that read ``pages`` standard pages from the book's start,
    and spent what is left of its 20 minutes on a page without text."""
    session = await create_test_reading_session(db_session, book, user_id, start_time)
    characters = pages * STANDARD_PAGE_CHARACTERS
    if pages:
        await create_test_page_view(db_session, session, 0, characters)
    reading_seconds = characters / READING_SPEED_CHARACTERS_PER_SECOND
    await create_test_page_view(
        db_session, session, characters, characters, seconds=max(0, 20 * 60 - reading_seconds)
    )
    return session


@contextmanager
def readers_today(day: date) -> Generator[None]:
    """Pin the day an activity window ends on, so a test asserts on a fixed grid."""
    app.dependency_overrides[reader_today] = lambda: day
    try:
        yield
    finally:
        del app.dependency_overrides[reader_today]


@contextmanager
def readers_now(moment: dt) -> Generator[None]:
    """Pin the moment it is on the server's clock, so a test asserts on a fixed schedule."""
    app.dependency_overrides[reader_now] = lambda: moment
    try:
        yield
    finally:
        del app.dependency_overrides[reader_now]


async def create_test_highlight_label(
    db_session: AsyncSession, user_id: int, book_id: int | None, color: str, label: str
) -> HighlightLabelModel:
    """Name a colour in one book, or globally when ``book_id`` is ``None``."""
    row = HighlightLabelModel(user_id=user_id, book_id=book_id, color=color, label=label)
    db_session.add(row)
    await db_session.commit()
    await db_session.refresh(row)
    return row


# Sent only by ``plugin_client``: the shared ``client`` announces nothing, like
# the web app, so a gate misplaced over a web endpoint fails a test.
SUPPORTED_CLIENT_HEADER_VALUE = (
    f"{KOREADER_PLUGIN}/{format_version(CLIENT_VERSION_REQUIREMENTS[KOREADER_PLUGIN].min_version)}"
)


# Test database URL (in-memory SQLite with aiosqlite)
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

# Create test engine with StaticPool to reuse the same connection
test_engine = create_async_engine(
    TEST_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)


# Enable SQLite foreign key enforcement for cascade deletes
@event.listens_for(test_engine.sync_engine, "connect")
def _set_sqlite_pragma(dbapi_connection: object, connection_record: object) -> None:  # pyright: ignore[reportUnusedFunction]
    cursor = dbapi_connection.cursor()  # type: ignore[union-attr]
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


# Create test session factory
TestSessionLocal = async_sessionmaker(
    autocommit=False, autoflush=False, bind=test_engine, expire_on_commit=False
)


@pytest.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    """Create a fresh database session for each test."""
    # Create all tables
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestSessionLocal() as session:
        # Create the default user that services expect
        default_user = User(id=1, email="admin@test.com")
        session.add(default_user)
        await session.commit()
        yield session

    # Drop all tables after test
    async with test_engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture
async def test_user(db_session: AsyncSession) -> User:
    """Get the default test user."""
    result = await db_session.execute(select(User).filter_by(id=1))
    user = result.scalar_one_or_none()
    assert user is not None
    return user


@contextmanager
def app_test_wiring(db_session: AsyncSession) -> Generator[None]:
    """Point the app at the test session, the local file store and a fake queue."""

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    # Always use local FileRepository in tests regardless of S3 env vars
    from src.infrastructure.library.repositories.file_repository import (  # noqa: PLC0415
        FileRepository,
    )

    app.dependency_overrides[get_db] = override_get_db
    container.shared.file_repository.override(FileRepository())

    # The SAQ queue is wired in the app lifespan, which ASGITransport skips.
    # Without a stand-in, every write path that enqueues an embedding fails at
    # DI resolution -- before the enqueuer's own error handling can swallow
    # anything -- so a note create would 500 in tests and nowhere else.
    container.job_queue_service.override(FakeJobQueue())

    try:
        yield
    finally:
        container.job_queue_service.reset_override()
        container.shared.file_repository.reset_override()
        app.dependency_overrides.clear()


@pytest.fixture
async def client(db_session: AsyncSession, test_user: User) -> AsyncGenerator[AsyncClient, None]:
    """Create a test client with database session and mocked authentication."""
    # Read off the ORM user once, here, rather than per request. Every test
    # shares one session, so a request that rolls back -- a rejected insert, say
    # -- expires this instance, and the next request's attribute access would
    # try to reload it from a dependency that cannot await.
    current_user = DomainUser.create_with_id(
        id=UserId(test_user.id),
        email=test_user.email,
        hashed_password=test_user.hashed_password,
        created_at=test_user.created_at,
        updated_at=test_user.updated_at,
    )

    async def override_get_current_user() -> DomainUser:
        return current_user

    async def override_get_authenticated_caller() -> AuthenticatedCaller:
        return AuthenticatedCaller(
            user=current_user,
            access_token_expires_at=dt.now(UTC) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES),
        )

    with app_test_wiring(db_session):
        app.dependency_overrides[get_current_user] = override_get_current_user
        app.dependency_overrides[get_authenticated_caller] = override_get_authenticated_caller
        # The publication routes authenticate on a cookie; the tests that drive
        # the cookie itself use `browser_client`, which overrides nothing.
        app.dependency_overrides[get_publication_reader] = override_get_current_user

        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as test_client:
            yield test_client


@pytest.fixture
async def failing_client(client: AsyncClient) -> AsyncGenerator[AsyncClient, None]:
    """``client``'s app, answering an unhandled error with its 500 instead of raising it."""
    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as lenient:
        yield lenient


@pytest.fixture
async def plugin_client(client: AsyncClient) -> AsyncGenerator[AsyncClient, None]:
    """A client announcing a KOReader plugin new enough to pass the version gate."""
    transport = ASGITransport(app=app)
    async with AsyncClient(
        transport=transport,
        base_url="http://test",
        headers={CLIENT_VERSION_HEADER: SUPPORTED_CLIENT_HEADER_VALUE},
    ) as announced_client:
        yield announced_client


@pytest.fixture
async def browser_client(db_session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    """A client carrying only the credential a test gives it, over ``https``.

    Deliberately not built on ``client``: what makes it unauthenticated is the
    absence of that fixture's overrides, and ``https`` is what keeps httpx's jar
    from dropping a ``Secure`` cookie the server sets.
    """
    # One app, one override map: a test holding `client` too would authenticate
    # every request through this one and prove nothing about the credential.
    assert get_current_user not in app.dependency_overrides, (
        "browser_client cannot be used alongside a fixture that overrides authentication"
    )

    with app_test_wiring(db_session):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="https://test") as browser:
            yield browser


@pytest.fixture
def job_queue(client: AsyncClient) -> FakeJobQueue:
    """The contract-checked queue fake the ``client`` fixture put on the container.

    Reached through the container rather than installed per-suite so there is
    exactly one fake queue per test: a second override would shadow the first,
    and assertions would read an empty call list while the enqueues went
    somewhere else.
    """
    queue = container.job_queue_service()
    assert isinstance(queue, FakeJobQueue)
    return queue


@pytest.fixture
def analytics_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """Switch analytics on for the instance."""
    monkeypatch.setattr(get_settings(), "ANALYTICS_ENABLED", True)


@pytest.fixture
async def other_user(db_session: AsyncSession) -> User:
    """A second account, for user-isolation cases."""
    user = User(id=OTHER_USER_ID, email="other@test.com")
    db_session.add(user)
    await db_session.commit()
    return user


@pytest.fixture
async def test_book(db_session: AsyncSession, test_user: User) -> Book:
    """Create a standard test book."""
    return await create_test_book(
        db_session=db_session,
        user_id=test_user.id,
        title="Test Book",
        authors="Test Author",
    )


@pytest.fixture
async def test_chapter(db_session: AsyncSession, test_book: Book) -> Chapter:
    """Create a standard test chapter attached to test_book."""
    chapter = chapter_row(book_id=test_book.id, name="Test Chapter")
    db_session.add(chapter)
    await db_session.commit()
    await db_session.refresh(chapter)
    return chapter


@pytest.fixture
async def test_highlight(db_session: AsyncSession, test_book: Book, test_user: User) -> Highlight:
    """Create a standard test highlight attached to test_book."""
    return await create_test_highlight(
        db_session=db_session,
        book=test_book,
        user_id=test_user.id,
        text="Test highlight text",
        datetime_str="2024-01-15 14:30:22",
    )


@pytest.fixture
async def test_flashcard(db_session: AsyncSession, test_book: Book) -> Flashcard:
    """Create a standard test flashcard attached to test_book."""
    return await create_test_flashcard(db_session, test_book)


@pytest.fixture
async def test_tag_group(db_session: AsyncSession, test_book: Book) -> TagGroup:
    """Create a standard test tag group attached to test_book."""
    tag_group = TagGroup(book_id=test_book.id, name="Test Group")
    db_session.add(tag_group)
    await db_session.commit()
    await db_session.refresh(tag_group)
    return tag_group


@pytest.fixture
async def test_tag(db_session: AsyncSession, test_book: Book, test_user: User) -> Tag:
    """Create a standard test tag in test_book."""
    tag = Tag(
        book_id=test_book.id,
        user_id=test_user.id,
        name="Test Tag",
    )
    db_session.add(tag)
    await db_session.commit()
    await db_session.refresh(tag)
    return tag


# Type alias for the book creation fixture (used across multiple test files)
CreateBookFunc = Callable[[dict[str, Any]], Awaitable[Book]]


@pytest.fixture
async def create_book(
    db_session: AsyncSession, test_user: User, storage_dir: Path
) -> CreateBookFunc:
    """Fixture factory for the test user's books, keyed by their E-reader Book ID as synced ones are."""

    async def _create_book(book_data: dict[str, Any]) -> Book:
        book = await create_test_book(db_session=db_session, user_id=test_user.id, **book_data)
        return await attach_minimal_epub(db_session, book, storage_dir)

    return _create_book


# --- AI endpoints -----------------------------------------------------------


@pytest.fixture
def ai_enabled(monkeypatch: pytest.MonkeyPatch) -> None:
    """Let the AI endpoints past ``require_ai_enabled``."""
    monkeypatch.setattr("src.infrastructure.common.dependencies.is_ai_enabled", lambda: True)


@pytest.fixture
async def epub_chapter(db_session: AsyncSession, test_book: Book) -> Chapter:
    """A chapter of an EPUB book, carrying the Character Offsets its text is read from."""
    return await create_test_chapter(
        db_session,
        test_book,
        "Test Chapter",
        offsets=CharacterRange(CharacterOffset(0), CharacterOffset(100)),
    )


@contextmanager
def observing_book_opener(
    opener: ObservedReadiumBookOpener,
) -> Generator[ObservedReadiumBookOpener]:
    """Serve every request's Readium book opener from ``opener``."""
    container.shared.readium_book_opener.override(opener)
    try:
        yield opener
    finally:
        container.shared.readium_book_opener.reset_override()


@pytest.fixture
def observed_book_opener() -> Iterator[ObservedReadiumBookOpener]:
    """The real Readium book opener, counting the EPUBs it opens and the
    Locators asked of them."""
    with observing_book_opener(ObservedReadiumBookOpener()) as service:
        yield service


@pytest.fixture
def broken_locators() -> Iterator[ObservedReadiumBookOpener]:
    """The real Readium book opener, but every Locator derivation raises, as
    an unforeseen bug in it would."""
    with observing_book_opener(ObservedReadiumBookOpener(breaks=Breaks.LOCATORS)) as service:
        yield service


@pytest.fixture
def chapter_content(client: AsyncClient) -> Iterator[FakeChapterContent]:
    """The text of the chapter under test: set ``.text``."""
    text = FakeChapterContent()
    container.shared.file_repository.override(StubFileRepository())
    container.shared.book_opener.override(text)
    yield text
    container.shared.book_opener.reset_last_overriding()
    container.shared.file_repository.reset_last_overriding()


@pytest.fixture
def scripted_model(monkeypatch: pytest.MonkeyPatch) -> ScriptedModel:
    """The model every real agent asks, for tests of the tools and what they return."""
    scripted = ScriptedModel()
    monkeypatch.setattr("src.infrastructure.ai.ai_agents.get_ai_model", lambda: scripted.model)
    return scripted


@pytest.fixture
async def discussion_id(
    ai_enabled: None, db_session: AsyncSession, test_user: User, test_chapter: Chapter
) -> int:
    discussion = await stored_ai_chat_session(
        db_session, test_chapter, AIChatSessionKind.DISCUSSION, test_user.id
    )
    return discussion.id


@pytest.fixture
def one_query_at_a_time(db_session: AsyncSession, monkeypatch: pytest.MonkeyPatch) -> None:
    """Fails a query that starts before the last one ended, which SQLite alone would let pass."""
    in_use = asyncio.Lock()

    def guarded[**P, T](query: Callable[P, Awaitable[T]]) -> Callable[P, Awaitable[T]]:
        async def run(*args: P.args, **kwargs: P.kwargs) -> T:
            assert not in_use.locked(), "two queries at once on one database session"
            async with in_use:
                await asyncio.sleep(0)
                return await query(*args, **kwargs)

        return run

    monkeypatch.setattr(db_session, "execute", guarded(db_session.execute))


@pytest.fixture
async def override_embedding_client() -> AsyncGenerator[FakeEmbeddingClient, None]:
    """Stub the embedding client so search embeds the query without a network call."""
    fake = FakeEmbeddingClient()
    container.shared.embedding_client.override(fake)
    yield fake
    container.shared.embedding_client.reset_override()


@pytest.fixture
def digest_agent(monkeypatch: pytest.MonkeyPatch) -> FakeAgent:
    """The agent ``generate_digest`` runs, recording the prompt it received."""
    return install_agent(monkeypatch, "get_digest_agent", FakeAgent(digest_output()))


@pytest.fixture
def quiz_start_agent(monkeypatch: pytest.MonkeyPatch) -> FakeAgent:
    """The agent ``start_quiz`` runs."""
    agent = FakeAgent("**Question 1/5:** What is the main topic?")
    return install_agent(monkeypatch, "get_quiz_start_agent", agent)


@pytest.fixture
def quiz_continuation_agent(monkeypatch: pytest.MonkeyPatch) -> FakeAgent:
    """The agent ``continue_ai_chat_session`` runs for a quiz."""
    agent = FakeAgent("**Question 2/5:** Why does it matter?")
    return install_agent(monkeypatch, "get_quiz_continuation_agent", agent)


@pytest.fixture
def discussion_agent(monkeypatch: pytest.MonkeyPatch) -> FakeAgent:
    """The agent ``continue_ai_chat_session`` runs for a discussion."""
    return install_agent(monkeypatch, "get_discussion_agent", FakeAgent("Tell me more."))


@pytest.fixture
def question_discussion_agent(monkeypatch: pytest.MonkeyPatch) -> FakeAgent:
    """The agent ``continue_ai_chat_session`` runs for a question discussion."""
    agent = FakeAgent("Your answer names the gate.")
    return install_agent(monkeypatch, "get_question_discussion_agent", agent)


@pytest.fixture
def flashcard_suggestion_agent(monkeypatch: pytest.MonkeyPatch) -> FakeAgent:
    """The agent ``generate_flashcard_suggestions`` runs."""
    agent = FakeAgent(flashcard_output([("Q1", "A1"), ("Q2", "A2")]))
    return install_agent(monkeypatch, "get_flashcard_suggestion_agent", agent)


def install_agent(monkeypatch: pytest.MonkeyPatch, factory: str, agent: FakeAgent) -> FakeAgent:
    monkeypatch.setattr(f"src.infrastructure.ai.ai_service.{factory}", lambda: agent)
    return agent


def install_chapter_flashcard_agent(
    monkeypatch: pytest.MonkeyPatch, terms: object, ideas: object
) -> FakeAgent:
    """Answer the term request with ``terms`` and the idea request with ``ideas``."""
    agent = FakeAgent(terms, ideas)
    return install_agent(monkeypatch, "get_chapter_flashcard_suggestion_agent", agent)


@pytest.fixture
def chapter_flashcard_suggestion_agent(monkeypatch: pytest.MonkeyPatch) -> FakeAgent:
    """The agent ``generate_chapter_flashcard_suggestions`` runs: terms first, then ideas."""
    return install_chapter_flashcard_agent(
        monkeypatch,
        flashcard_output([("Term Q1", "Term A1")]),
        flashcard_output([("Idea Q1", "Idea A1"), ("Idea Q2", "Idea A2")]),
    )


@pytest.fixture
def unfuzzed_scheduler() -> Iterator[None]:
    """Schedule without fuzz, so a due date is the one FSRS computes."""
    container.shared.review_scheduler.override(FsrsReviewScheduler(enable_fuzzing=False))
    yield
    container.shared.review_scheduler.reset_override()


# --- Flashcard reviews ---------------------------------------------------------


async def post_review(
    client: AsyncClient, flashcard_id: int, rating: str, reviewed_at: dt
) -> Response:
    return await client.post(
        f"/api/v1/flashcards/{flashcard_id}/reviews",
        json={"rating": rating, "reviewed_at": reviewed_at.isoformat()},
    )


async def record_review(
    client: AsyncClient, flashcard_id: int, rating: str, reviewed_at: dt
) -> dict[str, object]:
    response = await post_review(client, flashcard_id, rating, reviewed_at)
    assert response.status_code == HTTP_200_OK, response.text
    return response.json()


def at(value: object) -> dt:
    """Read a timestamp from a response."""
    assert isinstance(value, str)
    return dt.fromisoformat(value)


async def labels_on_the_book_page(client: AsyncClient, book_id: int) -> dict[int, dict[str, Any]]:
    """The label each of the book's highlights wears on the book page, by highlight id."""
    response = await client.get(f"/api/v1/books/{book_id}")
    assert response.status_code == HTTP_200_OK, response.text
    return {
        highlight["id"]: highlight["label"]
        for chapter in response.json()["chapters"]
        for highlight in chapter["highlights"]
    }
