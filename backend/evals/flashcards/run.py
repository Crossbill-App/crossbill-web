"""Generate flashcards for every frozen chapter with one variant of the instructions.

The chapter message is built by the production ``chapter_flashcard_prompt``. The
model is the one the backend is configured for (``AI_PROVIDER`` and
``AI_MODEL_NAME``), or with ``--claude-cli-model`` a model reached through
``claude -p`` and the Claude Code login. Writes
``data/runs/<variant>__<model>.json``.

Usage: ``uv run python -m evals.flashcards.run [--variant NAME] [--generations N]
[--claude-cli-model MODEL]``
"""

import argparse
import asyncio

from evals.flashcards.generators import GenerateCards, backend_model, claude_cli
from evals.flashcards.storage import (
    Card,
    ChapterResult,
    EvalRun,
    Fixture,
    load_fixtures,
    save_run,
)
from evals.flashcards.variants import BASELINE, VARIANTS, Variant
from src.config import get_settings
from src.infrastructure.ai.ai_service import chapter_flashcard_prompt

MAX_CONCURRENT_REQUESTS = 6


def _user_messages(variant: Variant, chapter_message: str) -> list[str]:
    if not variant.tasks:
        return [chapter_message]
    first, *rest = variant.tasks
    return [f"{chapter_message}\n\n{first.text}", *(task.text for task in rest)]


async def _generation(
    generate: GenerateCards, variant: Variant, chapter_message: str, limit: asyncio.Semaphore
) -> tuple[Card, ...]:
    async with limit:
        answers = await generate(_user_messages(variant, chapter_message))
    kinds = [task.kind for task in variant.tasks] or [None]
    return tuple(
        Card(question=card.question, answer=card.answer, kind=kind)
        for kind, cards in zip(kinds, answers, strict=True)
        for card in cards
    )


async def _chapter(
    generate: GenerateCards,
    variant: Variant,
    fixture: Fixture,
    generations: int,
    limit: asyncio.Semaphore,
) -> ChapterResult:
    chapter_message = chapter_flashcard_prompt(
        fixture.generation_input, chapter_id=fixture.chapter_id
    )
    cards = await asyncio.gather(
        *(_generation(generate, variant, chapter_message, limit) for _ in range(generations))
    )
    print(f"  {fixture.book_title} / {fixture.chapter_name}")
    return ChapterResult(chapter_id=fixture.chapter_id, generations=tuple(cards))


def _backend_model_name() -> str:
    model_name = get_settings().AI_MODEL_NAME
    if model_name is None:
        raise SystemExit("AI_PROVIDER and AI_MODEL_NAME must name the model to evaluate")
    return model_name


async def _main(variant_name: str, generations: int, claude_cli_model: str | None) -> None:
    variant = VARIANTS[variant_name]
    if claude_cli_model is None:
        model_name = _backend_model_name()
        generate = backend_model(variant.instructions)
    else:
        model_name = f"claude-cli/{claude_cli_model}"
        generate = claude_cli(claude_cli_model, variant.instructions)
    fixtures = load_fixtures()
    print(f"{variant_name} with {model_name}: {len(fixtures)} chapters x {generations} generations")
    limit = asyncio.Semaphore(MAX_CONCURRENT_REQUESTS)
    chapters = await asyncio.gather(
        *(_chapter(generate, variant, fixture, generations, limit) for fixture in fixtures)
    )
    path = save_run(
        EvalRun(
            variant=variant_name,
            model=model_name,
            instructions=variant.instructions,
            chapters=tuple(chapters),
            tasks=tuple(task.text for task in variant.tasks),
        )
    )
    print(f"wrote {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--variant", choices=sorted(VARIANTS), default=BASELINE)
    parser.add_argument("--generations", type=int, default=3)
    parser.add_argument("--claude-cli-model", metavar="MODEL")
    args = parser.parse_args()
    asyncio.run(_main(args.variant, args.generations, args.claude_cli_model))
