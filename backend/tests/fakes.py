"""Hand-written stand-ins for the external boundaries the API tests cannot reach."""

import inspect
import itertools
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum, auto
from types import SimpleNamespace
from typing import Literal

import pytest

from src.application.library.protocols.book_locations_service import BookLocations
from src.application.web_reader.locators import Locator, LocatorPlacement
from src.application.web_reader.protocols.readium_book_locations import ReadiumBookLocations
from src.domain.common.value_objects import (
    Caret,
    CharacterOffset,
    CharacterRange,
    XPoint,
    XPointRange,
)
from src.domain.library.exceptions import StoredEpubMissingError
from src.infrastructure.library.services.crossbill_location_book_locations_service import (
    CrossbillLocationBookLocationsService,
)
from src.infrastructure.web_reader.services.crossbill_location_readium_book_locations_service import (
    CrossbillLocationReadiumBookLocationsService,
)

PLACEHOLDER_EPUB = b"PK\x03\x04 not really an EPUB"


@dataclass(frozen=True)
class EnqueuedJob:
    function_name: str
    retries: int
    timeout_seconds: int
    kwargs: dict[str, object]


class FakeJobQueue:
    """Records jobs, checking each enqueue against the real SAQ task's signature.

    It reports a mismatch through ``pytest.fail`` rather than raising ``TypeError``
    on purpose: the enqueue seams catch ``Exception`` and log, so a plain error
    would be swallowed here exactly as it is in production and prove nothing.
    """

    def __init__(self) -> None:
        self.enqueued: list[EnqueuedJob] = []
        self.aborted: list[str] = []
        self.fail_after: int | None = None
        self.unique_keys: set[str] = set()
        self._keys = itertools.count()

    async def enqueue(
        self,
        function_name: str,
        retries: int = 3,
        timeout_seconds: int = 300,
        **kwargs: object,
    ) -> str:
        _check_task_signature(function_name, kwargs)
        if self.fail_after is not None and len(self.enqueued) >= self.fail_after:
            raise RuntimeError("queue is down")
        self.enqueued.append(EnqueuedJob(function_name, retries, timeout_seconds, kwargs))
        return f"saq:test:{next(self._keys)}"

    async def enqueue_unique(
        self, function_name: str, key: str, timeout_seconds: int = 300
    ) -> None:
        _check_task_signature(function_name, {})
        if key not in self.unique_keys:
            self.unique_keys.add(key)
            self.enqueued.append(EnqueuedJob(function_name, 1, timeout_seconds, {}))

    async def abort(self, job_key: str) -> None:
        self.aborted.append(job_key)

    def jobs(self, function_name: str) -> list[EnqueuedJob]:
        return [job for job in self.enqueued if job.function_name == function_name]


def _check_task_signature(function_name: str, kwargs: dict[str, object]) -> None:
    from src import worker  # noqa: PLC0415

    task = getattr(worker, function_name, None)
    if task is None:
        return
    try:
        # SimpleNamespace stands in for the ctx SAQ passes positionally.
        inspect.signature(task).bind(SimpleNamespace(), **kwargs)
    except TypeError as exc:
        pytest.fail(f"enqueue({function_name!r}) does not match the task: {exc}")


@dataclass
class FakeEmbeddingClient:
    """Answers a text from ``vectors``, else with ``vector``; records each batch it embedded."""

    vector: list[float] = field(default_factory=lambda: [1.0, 0.0])
    vectors: dict[str, list[float]] = field(default_factory=dict)
    calls: list[list[str]] = field(default_factory=list)

    async def embed(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [list(self.vectors.get(text, self.vector)) for text in texts]


@dataclass(frozen=True)
class TextOnlyBook:
    """A book that reads ``text`` for any range of it and holds no place an xpoint
    could name."""

    text: str

    @property
    def total_characters(self) -> CharacterOffset:
        return CharacterOffset(len(self.text))

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        return None

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        return None

    def text_of(self, characters: CharacterRange) -> str:
        return self.text

    def target_of(self, href: str) -> Caret | None:
        return None


@dataclass
class FakeChapterText:
    """Opens any EPUB as a book whose every range reads ``text``."""

    text: str = "The chapter is about testing."
    rule_version: int = CrossbillLocationBookLocationsService.rule_version

    def open(self, epub_content: bytes) -> TextOnlyBook:
        return TextOnlyBook(self.text)


class StubFileRepository:
    """Serves the same placeholder EPUB for every file and stores nothing."""

    async def save_epub(self, filename: str, content: bytes) -> str:
        return filename

    async def save_cover(self, filename: str, content: bytes) -> str:
        return filename

    async def delete_epub(self, filename: str) -> bool:
        return True

    async def delete_cover(self, filename: str | None) -> bool:
        return True

    async def get_epub(self, filename: str) -> bytes:
        return PLACEHOLDER_EPUB

    async def get_cover(self, filename: str | None) -> bytes | None:
        return None


class EpubsByName(StubFileRepository):
    """Serves the EPUBs it holds by file name, and has lost any other name."""

    def __init__(self, epubs: dict[str, bytes]) -> None:
        self._epubs = epubs

    async def get_epub(self, filename: str) -> bytes:
        if filename not in self._epubs:
            raise StoredEpubMissingError(filename)
        return self._epubs[filename]


class Breaks(Enum):
    """Which answers of an opened book raise, as an unforeseen bug in them would."""

    LOCATORS = auto()
    OFFSETS = auto()


class ObservedBook[B: BookLocations]:
    """An opened book that answers as the real one does, raising where ``breaks`` says."""

    def __init__(self, book: B, *, breaks: Breaks | None) -> None:
        self._book = book
        self._breaks = breaks

    @property
    def total_characters(self) -> CharacterOffset:
        return self._book.total_characters

    def offset_of(self, xpoint: XPoint) -> CharacterOffset | None:
        return self._answer(Breaks.OFFSETS, lambda: self._book.offset_of(xpoint))

    def range_of(self, xpoints: XPointRange) -> CharacterRange | None:
        return self._answer(Breaks.OFFSETS, lambda: self._book.range_of(xpoints))

    def text_of(self, characters: CharacterRange) -> str:
        return self._book.text_of(characters)

    def target_of(self, href: str) -> Caret | None:
        return self._book.target_of(href)

    def _answer[T](self, kind: Breaks, answer: Callable[[], T]) -> T:
        if self._breaks is kind:
            raise RuntimeError(f"the {kind.name.lower()} broke")
        return answer()


class ObservedReadiumBook(ObservedBook[ReadiumBookLocations]):
    """An opened book that answers in Locators as the real one does, counting the
    Locators it is asked for."""

    def __init__(self, book: ReadiumBookLocations, *, breaks: Breaks | None) -> None:
        super().__init__(book, breaks=breaks)
        self.locator_calls = 0

    def locator_of(self, xpoints: XPointRange) -> Locator | None:
        self.locator_calls += 1
        return self._answer(Breaks.LOCATORS, lambda: self._book.locator_of(xpoints))

    def caret_locator_of(self, xpoint: XPoint) -> Locator | None:
        self.locator_calls += 1
        return self._answer(Breaks.LOCATORS, lambda: self._book.caret_locator_of(xpoint))

    def place(self, locator: Locator) -> LocatorPlacement:
        return self._book.place(locator)


class ObservedBookLocations(CrossbillLocationBookLocationsService):
    """The real service, its books raising where ``breaks`` says."""

    def __init__(self, *, breaks: Literal[Breaks.OFFSETS] | None = None) -> None:
        self._breaks = breaks

    def open(self, epub_content: bytes) -> ObservedBook[BookLocations]:  # pyright: ignore[reportIncompatibleMethodOverride]
        return ObservedBook(super().open(epub_content), breaks=self._breaks)


class ObservedReadiumBookLocations(CrossbillLocationReadiumBookLocationsService):
    """The real Readium service, counting the EPUBs it opens and the Locators asked of
    them."""

    def __init__(self, *, breaks: Literal[Breaks.LOCATORS] | None = None) -> None:
        self._breaks = breaks
        self.opened: list[ObservedReadiumBook] = []

    @property
    def opens(self) -> int:
        return len(self.opened)

    @property
    def locator_calls(self) -> int:
        return sum(book.locator_calls for book in self.opened)

    def open(self, epub_content: bytes) -> ObservedReadiumBook:  # pyright: ignore[reportIncompatibleMethodOverride]
        book = ObservedReadiumBook(super().open(epub_content), breaks=self._breaks)
        self.opened.append(book)
        return book
