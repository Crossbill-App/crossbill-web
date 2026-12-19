"""Lay the cards of one or more eval runs out per chapter, with room for a note on each.

Writes a markdown file under ``data/reports/``. Each card ends in an empty
``note:`` line: the reader fills in what is wrong with the card, and leaves it
empty when the card is good.

With ``--app-url`` each chapter links to its page in that Crossbill instance,
where its digest, highlights and flashcards are.

Usage: ``uv run python -m evals.flashcards.report NAME [RUN_FILE ...] [--app-url URL]``
(every run under ``data/runs/`` when no file is named)
"""

import argparse
import statistics
from pathlib import Path

from evals.flashcards.checks import answer_word_count, distinct_question_count
from evals.flashcards.storage import (
    DATA_DIR,
    RUN_DIR,
    ChapterResult,
    EvalRun,
    Fixture,
    load_fixtures,
    load_run,
)

REPORT_DIR = DATA_DIR / "reports"
LONG_ANSWER_WORDS = 20


def _summary_row(run: EvalRun, chapter_ids: frozenset[int]) -> str:
    chapters = [chapter for chapter in run.chapters if chapter.chapter_id in chapter_ids]
    answers = [
        answer_word_count(card.answer)
        for chapter in chapters
        for cards in chapter.generations
        for card in cards
    ]
    long_share = sum(words > LONG_ANSWER_WORDS for words in answers) / len(answers)
    distinct_share = statistics.mean(_distinct_share(chapter) for chapter in chapters)
    return (
        f"| {run.name} | {len(answers)} | {statistics.median(answers):g} | {max(answers)} "
        f"| {long_share:.0%} | {distinct_share:.0%} |"
    )


def _distinct_share(chapter: ChapterResult) -> float:
    questions = [card.question for cards in chapter.generations for card in cards]
    return distinct_question_count(questions) / len(questions)


def chapter_link(fixture: Fixture, app_url: str) -> str:
    url = f"{app_url.rstrip('/')}/book/{fixture.book_id}/structure?chapterId={fixture.chapter_id}"
    return f"[Open the chapter and its digest in Crossbill]({url})"


def _chapter_section(fixture: Fixture, runs: list[EvalRun], app_url: str | None) -> list[str]:
    context = fixture.generation_input.context
    lines = [
        f"## {fixture.book_title}: {fixture.chapter_name.strip()}",
        "",
        f"Chapter {fixture.chapter_id}, {len(fixture.generation_input.text)} characters, "
        f"{len(context.highlights)} highlights, "
        f"{len(context.flashcard_questions)} existing flashcards.",
        "",
    ]
    if app_url is not None:
        lines += [chapter_link(fixture, app_url), ""]
    if context.flashcard_questions:
        lines += ["Existing flashcard questions:", ""]
        lines += [f"- {question}" for question in context.flashcard_questions]
        lines.append("")
    for run in runs:
        chapter = next(c for c in run.chapters if c.chapter_id == fixture.chapter_id)
        lines += [f"### {run.name}", ""]
        for number, cards in enumerate(chapter.generations, start=1):
            lines += [f"Generation {number}:", ""]
            for card in cards:
                kind = f"[{card.kind}] " if card.kind else ""
                lines += [
                    f"- {kind}Q: {card.question}",
                    f"  A: {card.answer} ({answer_word_count(card.answer)} words)",
                    "  note:",
                    "",
                ]
    return lines


def render(runs: list[EvalRun], fixtures: list[Fixture], app_url: str | None) -> str:
    # A run may hold chapters that have since left the frozen set.
    chapter_ids = frozenset(fixture.chapter_id for fixture in fixtures)
    lines = [
        "# Chapter flashcard eval",
        "",
        f"| Run | Cards | Median answer words | Longest answer | Over {LONG_ANSWER_WORDS} words "
        "| Distinct questions per chapter |",
        "|---|---|---|---|---|---|",
        *(_summary_row(run, chapter_ids) for run in runs),
        "",
    ]
    for fixture in fixtures:
        lines += _chapter_section(fixture, runs, app_url)
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="file name of the report, without extension")
    parser.add_argument("run_files", nargs="*", type=Path, metavar="RUN_FILE")
    parser.add_argument("--app-url", metavar="URL", help="base URL of the Crossbill instance")
    args = parser.parse_args()
    run_files: list[Path] = args.run_files or sorted(RUN_DIR.glob("*.json"))
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / f"{args.name}.md"
    if report_path.exists():
        raise SystemExit(f"{report_path} exists and may hold notes; pick another name")
    report_path.write_text(
        render([load_run(path) for path in run_files], load_fixtures(), args.app_url)
    )
    print(f"wrote {report_path}")
