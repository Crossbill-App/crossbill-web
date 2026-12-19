"""The instructions under comparison, by name. ``baseline`` is what production runs."""

from dataclasses import dataclass

from src.infrastructure.ai.ai_agents import CHAPTER_FLASHCARD_INSTRUCTIONS, FLASHCARD_PRINCIPLES

BASELINE = "baseline"


@dataclass(frozen=True)
class Task:
    """One request of a conversation about a chapter, and the kind of card it asks for."""

    kind: str
    text: str


@dataclass(frozen=True)
class Variant:
    instructions: str
    # One request per task, in one conversation: the first follows the chapter
    # message, each later one follows the cards before it. Without tasks the
    # chapter message is the only request, as in production.
    tasks: tuple[Task, ...] = ()


def _edited(instructions: str, replacements: dict[str, str]) -> str:
    """The instructions with passages replaced, so a variant reads as its difference."""
    for old, new in replacements.items():
        if instructions.count(old) != 1:
            raise ValueError(f"expected exactly one occurrence of {old!r} in the instructions")
        instructions = instructions.replace(old, new)
    return instructions


_TIGHT_ANSWERS = {
    "answer: [Precise answer]": (
        "answer: [Only what the question asks for, in as few words as it takes]"
    ),
    "* Keep each answer to at most two sentences.\n": """
ANSWERS:
The reader recalls the answer from memory and checks it against the card, so
every extra clause is one more thing to recall or to get wrong.
* Answer only what the question asks. Leave out background, examples, caveats,
  consequences and related facts, even when they are true and interesting.
* Aim for under 15 words: a phrase or one short sentence. When the answer needs
  more, the question is too broad, so ask a narrower one.
* Write no parentheses and no asides. A point worth adding is either part of
  the answer in plain words or does not belong on the card.
* When the question asks for one number, name or term, the answer is that
  alone, with nothing around it.
""",
}

_WORDING = """WORDING:
* Ask exactly one thing per flashcard. "What is X, and why does it matter?" is
  two flashcards: write the one more worth remembering.
* Use plain, everyday words, simpler than the book's own sentences. When the
  book is abstract or wordy, say the idea the way you would explain it aloud.
* Say the idea directly in plain words. Do not give an abstract label first and
  explain it afterwards.
* Name the concept the flashcard is about in the question.
* Do not attribute the question to the book or its writer ("according to the
  author", "what does Smith say"): the reader knows which book the flashcard
  is from.
* Test the point itself, not a detail around it such as how the writer came to
  it or reacted to it.
"""

_PLAIN_QUESTIONS = {
    "* Keep each answer to at most two sentences.\n": (
        f"* Keep each answer to at most two sentences.\n\n{_WORDING}"
    ),
}

_TERMS_THEN_IDEAS_INSTRUCTIONS = f"""
Generate Anki flashcards about one book chapter the reader has just read, using
these evidence-based principles:
{FLASHCARD_PRINCIPLES}
THE CONVERSATION:
The first message contains the chapter content. It may also contain the
passages the reader highlighted, their own gist of the chapter, their answers
to comprehension questions, and the questions of flashcards they already have.
Each message ends in a task that says which flashcards to write now.

IN EVERY TASK:
* Prefer what the reader highlighted, wrote in their gist or answered: it shows
  what they found important. Do not test the reader's own wording.
* Never repeat or rephrase an existing flashcard question, or a flashcard from
  an earlier task.

{_WORDING}"""

_TERMS_TASK = """TASK: TERM FLASHCARDS
Write flashcards for the terms this chapter defines or relies on: named
concepts, technical vocabulary, the writer's own coinages.
* One flashcard per term, for up to four terms, the most important first. Write
  fewer when the chapter has fewer, and none when it has no term worth
  remembering.
* Question: ask what the term means, or describe the thing and ask for its
  term.
* Answer: the definition alone, as a phrase of about twelve words or fewer in
  plain words. No examples and no background.
"""

_IDEAS_TASK = """TASK: IDEA FLASHCARDS
Now write flashcards for the chapter's ideas: its central claims, mechanisms,
distinctions, causes and effects, and how they connect.
* One to four flashcards, spread across the whole chapter: beginning, middle
  and end, not only its opening.
* Do not ask for the definition of a term. The term flashcards cover those, and
  these may build on them.
* Answer in one or two plain sentences that give the reasoning, and nothing the
  question did not ask for.
"""

_TAUGHT_TERMS_TASK = """TASK: TERM FLASHCARDS
Write flashcards for the terms this chapter teaches: a term counts when the
chapter itself defines it or spends a passage explaining what it means. A word
the chapter only uses in passing, or that an educated reader already knows, is
not one of its terms.
* One flashcard per term, for at most four terms, the most important first.
* Many chapters teach only one or two terms, and some teach none. Returning
  fewer flashcards, or an empty list, is then the correct answer: a flashcard
  for a term the chapter does not teach is worse than no flashcard.
* Question: ask what the term means, or describe the thing and ask for its
  term.
* Answer: the definition alone, as a phrase of about twelve words or fewer in
  plain words. No examples and no background.
"""

_FOCUSED_IDEAS_TASK = """TASK: IDEA FLASHCARDS
Now write flashcards for the chapter's ideas: its central claims, mechanisms,
distinctions, causes and effects, and how they connect.
* One to four flashcards, spread across the whole chapter: beginning, middle
  and end, not only its opening.
* Do not ask for the definition of a term. The term flashcards cover those, and
  these may build on them.
* Answer with the reasoning the question asks for, in short plain sentences.
  Stop when the question is answered: a sentence that adds a further
  consequence, a restatement or advice is not part of the answer. Two short
  sentences are better than one long one, so do not fold extra clauses into a
  sentence to keep it single.
"""

VARIANTS: dict[str, Variant] = {
    BASELINE: Variant(CHAPTER_FLASHCARD_INSTRUCTIONS),
    "tight-answers": Variant(_edited(CHAPTER_FLASHCARD_INSTRUCTIONS, _TIGHT_ANSWERS)),
    "plain-questions": Variant(_edited(CHAPTER_FLASHCARD_INSTRUCTIONS, _PLAIN_QUESTIONS)),
    "terms-then-ideas": Variant(
        _TERMS_THEN_IDEAS_INSTRUCTIONS,
        tasks=(Task("term", _TERMS_TASK), Task("idea", _IDEAS_TASK)),
    ),
    "taught-terms-then-focused-ideas": Variant(
        _TERMS_THEN_IDEAS_INSTRUCTIONS,
        tasks=(Task("term", _TAUGHT_TERMS_TASK), Task("idea", _FOCUSED_IDEAS_TASK)),
    ),
}
