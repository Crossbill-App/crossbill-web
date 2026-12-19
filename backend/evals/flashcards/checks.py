"""Measurements of generated flashcards that need no model to judge."""

import re
from collections.abc import Sequence

# Two questions sharing at least this share of their words (Jaccard) ask the
# same thing. Rewordings of one question land near 0.8; different questions
# that share a stock opening ("What is the purpose of ...") land near 0.5.
SAME_QUESTION_SIMILARITY = 0.7

_WORD = re.compile(r"\w+")


def answer_word_count(answer: str) -> int:
    return len(answer.split())


def distinct_question_count(questions: Sequence[str]) -> int:
    """How many different things the questions ask, counting rewordings once."""
    distinct: list[frozenset[str]] = []
    for question in questions:
        words = _words(question)
        if not any(_similarity(words, seen) >= SAME_QUESTION_SIMILARITY for seen in distinct):
            distinct.append(words)
    return len(distinct)


def _words(text: str) -> frozenset[str]:
    return frozenset(_WORD.findall(text.lower()))


def _similarity(left: frozenset[str], right: frozenset[str]) -> float:
    union = left | right
    if not union:
        return 1.0
    return len(left & right) / len(union)
