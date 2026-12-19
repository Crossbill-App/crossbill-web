"""The eval's files on disk: frozen chapters and the cards generated from them.

Everything lives under ``data/``, which git ignores: the chapters are
copyrighted text and the reader's own highlights and notes.
"""

from dataclasses import dataclass
from pathlib import Path

from pydantic import TypeAdapter

from src.application.learning.protocols.chapter_generation_context import ChapterGenerationInput

DATA_DIR = Path(__file__).resolve().parent / "data"
FIXTURE_DIR = DATA_DIR / "fixtures"
RUN_DIR = DATA_DIR / "runs"


@dataclass(frozen=True)
class Fixture:
    """One chapter's generation input as it was when frozen."""

    chapter_id: int
    book_id: int
    book_title: str
    chapter_name: str
    generation_input: ChapterGenerationInput


@dataclass(frozen=True)
class Card:
    question: str
    answer: str
    # The request that produced the card, for variants that make several.
    kind: str | None = None


@dataclass(frozen=True)
class ChapterResult:
    chapter_id: int
    # One tuple of cards per generation of the same chapter.
    generations: tuple[tuple[Card, ...], ...]


@dataclass(frozen=True)
class EvalRun:
    """Every card one variant produced with one model."""

    variant: str
    model: str
    instructions: str
    chapters: tuple[ChapterResult, ...]
    # The task of each request after the instructions, for variants that make several.
    tasks: tuple[str, ...] = ()

    @property
    def name(self) -> str:
        return f"{self.variant} / {self.model}"


_FIXTURE = TypeAdapter(Fixture)
_RUN = TypeAdapter(EvalRun)


def save_fixture(fixture: Fixture) -> Path:
    FIXTURE_DIR.mkdir(parents=True, exist_ok=True)
    path = FIXTURE_DIR / f"{fixture.chapter_id}.json"
    path.write_bytes(_FIXTURE.dump_json(fixture, indent=2))
    return path


def load_fixtures() -> list[Fixture]:
    paths = sorted(FIXTURE_DIR.glob("*.json"), key=lambda path: int(path.stem))
    if not paths:
        raise FileNotFoundError(f"no frozen chapters in {FIXTURE_DIR}; run the freeze step first")
    return [_FIXTURE.validate_json(path.read_bytes()) for path in paths]


def save_run(run: EvalRun) -> Path:
    RUN_DIR.mkdir(parents=True, exist_ok=True)
    model = run.model.replace("/", "_").replace(":", "_")
    path = RUN_DIR / f"{run.variant}__{model}.json"
    path.write_bytes(_RUN.dump_json(run, indent=2))
    return path


def load_run(path: Path) -> EvalRun:
    return _RUN.validate_json(path.read_bytes())
