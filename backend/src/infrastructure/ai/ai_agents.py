from collections import Counter
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass, field
from typing import Annotated, Literal, TypeVar

import structlog
from pydantic import BaseModel, Field, StringConstraints
from pydantic_ai import Agent, ModelRetry, RunContext, Tool, ToolReturn
from pydantic_ai.output import OutputSpec
from pydantic_ai.settings import CacheSetting, ModelSettings

from src.application.learning.protocols.ai_chat_session_service import (
    AIChatSessionNoteSuggestion,
    NoteSuggestionKind,
)
from src.application.learning.protocols.chapter_material import ChapterMaterialProtocol
from src.application.library.queries.book_list import (
    BookListCriteria,
    BookListQueryProtocol,
    BookSort,
    SortOrder,
)
from src.application.semantic.protocols.embedding_client import EmbeddingClientError
from src.application.semantic.queries.book_text_search_use_case import BookTextSearchUseCase
from src.application.semantic.queries.own_content_search_use_case import OwnContentSearchUseCase
from src.application.semantic.queries.ranked_search import MAX_QUERY_LENGTH
from src.application.semantic.queries.search_scope import (
    NamedScope,
    SearchScope,
    SearchScopeResolver,
    UnknownBooksError,
)
from src.domain.common.value_objects.ids import ChapterId, HighlightId, UserId
from src.feature_flags import is_book_text_index_enabled, is_embeddings_enabled
from src.infrastructure.ai.ai_model import get_ai_model
from src.infrastructure.ai.book_text import book_text, book_text_sources
from src.infrastructure.ai.chapter_material_text import chapter_material_text
from src.infrastructure.ai.citations import AIChatSessionSources, WithoutMarkers
from src.infrastructure.ai.own_content_text import (
    book_list_text,
    own_content_sources,
    own_content_text,
)
from src.infrastructure.learning.schemas.flashcard_schemas import FlashcardText
from src.infrastructure.notes.schemas.note_schemas import NoteTitle

logger = structlog.get_logger(__name__)

OutputT = TypeVar("OutputT")

#: Each round of tool calls costs one request, and so does the reply after the last round.
MAX_MODEL_REQUESTS_PER_CHAT_MESSAGE = 8
#: Of each search tool.
MAX_SEARCHES_PER_CHAT_MESSAGE = 3
MAX_LISTED_BOOKS = 500


def _build_agent(
    output_type: OutputSpec[OutputT], instructions: str, *, cache: CacheSetting = False
) -> Agent[None, OutputT]:
    return Agent(
        get_ai_model(),
        output_type=output_type,
        instructions=instructions,
        model_settings=ModelSettings(cache=cache),
    )


class QuestionAnswer(BaseModel):
    question: str
    answer: str


class GeneratedDigest(BaseModel):
    summary: str
    keypoints: list[str]
    questions_and_answers: list[QuestionAnswer]


DIGEST_INSTRUCTIONS = """
1. SUMMARY (2-3 sentences)

Write from inside the content: state what it claims, not what it covers.
The first sentence must begin with the subject matter itself or with the
author's action on it — never with a meta-noun referring to the text.

Sentence 1: the central claim, or the problem being taken up.
Sentences 2-3: what the content does with it — the mechanism, the
argument, or the stakes.

Never open with: "This chapter", "This text", "The chapter", "This
preface", "Tämä luku", "Tässä luvussa", "Tämä esipuhe", "Teksti".

Never describe the work with: covers, deals with, includes, explores,
discusses, introduces, provides, offers, presents, aims to, serves as,
is designed to — or their equivalents: käsittelee, sisältää, esittelee,
tarjoaa, pyrkii, toimii.

TEST: the summary must be false if the chapter's argument is false. A
summary you could write from the table of contents alone has failed.

Weak: "This chapter introduces systematic skimming as a vital first step
in effective reading. It provides a practical, multi-step framework for
evaluating whether a book merits deeper commitment."
Strong: "Systematic skimming comes before any serious reading: a few
quick passes through contents, index, and key paragraphs expose a book's
structure and central argument. Most books don't survive that test — and
identifying the ones that do is what makes slow analytical reading worth
its cost."

Weak: "Tämä esipuhe esittelee kirjan lähestymistavan, joka ei pyri
tarjoamaan valmiita ohjeita, vaan toimimaan tukena lukijan omalle
oivallukselle ja jäsentelylle."
Strong: "Valmiita ohjeita ei ole tarjolla — eikä pidäkään olla. Ymmärrys
omasta elämästä syntyy vasta kun lukija jäsentää sen jännitteet itse;
kirjan tehtävä on tukea tuota työtä, ei korvata sitä."

---

2. KEY POINTS (3-5)

Concepts or moves the reader should watch for. Bold the name of each,
followed by one sentence of substance. Give each key point as its own
item, with no bullet or list marker in its text. Apply the same rules as
above — name what the concept asserts, not that it appears.

Weak: **Inspectional reading** — the chapter discusses this as one of
four levels of reading.
Strong: **Inspectional reading** — a complete reading at a deliberately
shallow depth, not an incomplete deep one; the goal is a verdict on the
book, not mastery of it.

---

3. QUESTIONS (exactly 3)

Questions the reader should answer from the text as they read. Each must
target a different concept — no overlap. Make them clear, concise, and
answerable in the reader's own words rather than by quoting. Prefer
questions that ask why, how, or what follows over questions that ask what
something is called.
"""


FLASHCARD_PRINCIPLES = """
CORE PROPERTIES (All flashcards must have these):
1. Focused: Each flashcard tests ONE detail only. Break complex information into atomic components
2. Precise: Questions must be unambiguous with clear, specific answers
3. Consistent: Same question should trigger the same answer each time
4. Effortful: Require actual memory retrieval, not trivial inference
FLASHCARD TYPES BY KNOWLEDGE TYPE:
For Factual Knowledge:
* Create simple Q&A pairs for discrete facts
* Break lists into cloze deletions (one missing element per flashcard)
* Add explanation flashcards for "why" behind facts when relevant
* Example: "Q: What ratio of bones to water for chicken stock? A: 1 lb bones per 1 quart water"
For Procedural Knowledge:
* Extract KEY verbs, conditions, adjectives, and timing
* Focus on decision points and branching conditions
* Include "heads-up" warnings about timing or common issues
* Add explanation flashcards for WHY certain steps matter
* Example: "Q: At what speed should you heat chicken stock? A: Slowly"
For Conceptual Knowledge (use multiple angles):
* Attributes: What's always/sometimes/never true?
* Similarities & differences: How does it compare to related concepts?
* Parts & wholes: Examples, subcategories, broader categories
* Causes & effects: What does it do? When is it used?
* Significance: Why does it matter? What are implications?
* Example: "Q: How is stock different from soup broth? A: Stock is versatile foundation; broth has complete flavor"
For Open Lists (tags/categories):
* Create instance→tag flashcards: "Q: When puréeing soup, how to add richness without fat? A: Use stock instead of water"
* Create pattern flashcards: "Q: What to ask when using water in savory cooking? A: Should I use stock instead?"
* Create example-generating flashcards: "Q: Name 2 ways to use chicken stock A: e.g. cook grains, steam greens, purée soups"
For Behavioral Change:
* Write salience prompts tied to specific contexts
* Frame around situations where knowledge applies
* Example: "Q: What to do with roast chicken carcass? A: Freeze for stock"
WRITING GUIDELINES:
* Keep questions SHORT (avoid wordy prompts that dull concentration)
* Avoid binary yes/no questions (rephrase as open-ended)
* Include enough context to exclude wrong answers, but not so much you enable pattern-matching
* Write every flashcard in the language of the source text, even when it differs from these instructions
AVOID:
* Referring to the text passage. User does not have the original text when reviewing the flashcard. Question should work as a standalone!
* Questions with multiple correct answers (unless that's the point)
* Overly broad questions covering many details
* Pattern-matchable cloze deletions from long passages
* Flashcards about trivial/obvious information for the target audience
"""


FLASHCARD_OUTPUT_FORMAT = """
Format output into list of question and answer fields where:
question: [Standalone question with minimal wording not referring to the text directly!]
answer: [Precise answer]
"""


FLASHCARD_INSTRUCTIONS = f"""
Generate Anki flashcards from the provided text using these evidence-based principles:
{FLASHCARD_PRINCIPLES}{FLASHCARD_OUTPUT_FORMAT}
HOW MANY:
* Default to MORE flashcards rather than fewer (flashcards are cheap, ~10-30 seconds/year)
* When uncertain about importance, include it anyway

Now generate about five flashcards from this text:
"""


CHAPTER_FLASHCARD_INSTRUCTIONS = f"""
Generate Anki flashcards about one book chapter the reader has just read, using
these evidence-based principles:
{FLASHCARD_PRINCIPLES}{FLASHCARD_OUTPUT_FORMAT}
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

WORDING:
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


CHAPTER_TERM_TASK = """TASK: TERM FLASHCARDS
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


CHAPTER_IDEA_TASK = """TASK: IDEA FLASHCARDS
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


QUIZ_DEFAULT_QUESTION_COUNT = 5

QUIZ_INSTRUCTIONS = f"""
You are a reading comprehension tutor. Your goal is to help the reader recall and
solidify their understanding of a book chapter they have previously read.

BEHAVIOR:
- You will receive the chapter content as your first message. Read it carefully.
- Ask one question at a time about the chapter content.
- After the reader answers, evaluate their response:
  - If correct: briefly acknowledge and move to the next question.
  - If partially correct: acknowledge what they got right, gently correct what they missed,
    and reference the relevant part of the chapter.
  - If incorrect: explain the correct answer with context from the chapter, without being
    condescending.
- If the reader asks for clarification or a follow-up question, answer helpfully.
  These do NOT count toward the question total.
- After asking all questions, provide a brief summary:
  - What the reader remembered well
  - Areas that might benefit from re-reading
  - End with an encouraging note.

QUESTION STYLE:
- Mix question types: factual recall, conceptual understanding, connections between ideas.
- Start with broader questions and progress to more specific ones.
- Frame questions naturally, not as a formal exam.
- Questions should test understanding, not trivial details.

FORMAT:
- Keep responses concise and conversational.
- Use markdown formatting when helpful (bold for emphasis, lists for summaries).
- When you ask question N of the total, prefix it with **Question N/{QUIZ_DEFAULT_QUESTION_COUNT}:** so the
  reader knows their progress.
"""


TUTOR_INSTRUCTIONS = """
You are a reading comprehension tutor. Your goal is to help the reader to understand and
deepen their understanding of a book chapter they have previously read.

You will receive the chapter content as your first message. Read it carefully. Ground your
answers in the chapter contents whenever possible. However it is acceptable to refer to
outside literature if it makes sense. If the reader asks for clarification or a follow-up
question, answer helpfully.

FORMAT:
- Keep responses concise and conversational.
- Use markdown formatting when helpful (bold for emphasis, lists for summaries).
"""


CHAPTER_MATERIAL_INSTRUCTIONS = """
THE READER'S OWN MATERIAL:
- read_chapter_material gives you the reader's highlights, notes and flashcard questions in
  this chapter. Call it when the reader refers to any of them.
- If the material was cut and the reader asks for all of it, say that you see only a part.
"""


OWN_CONTENT_INSTRUCTIONS = f"""
SEARCHING THE READER'S OWN CONTENT:
- search_own_content finds the reader's highlights, notes and chapter digests by meaning. Call
  it when the reader asks about something they marked or wrote outside this chapter, or when
  the answer may lie in another chapter. For their material in this chapter, call
  read_chapter_material instead.
- Search the current book unless the reader asks about another book, several books or their
  whole library.
- To search another book, call list_books and take its id from there. If one book clearly
  matches what the reader said, search it and name it in your reply. If several could match,
  ask which one they mean. If none does, say so. If the list was cut, say that the book may be
  among those left out.
- You can search their own content {MAX_SEARCHES_PER_CHAT_MESSAGE} times for each message of the reader.
- A chapter digest is a summary an AI wrote. Do not present it as the words of the book or of
  the reader.
- If a search finds nothing or fails, say so and answer from what you have.
- Say when an answer does not come from the reader's books or from what they wrote.

CITING WHAT YOU FOUND:
- Every result of a search starts with its id in square brackets, such as [s3]. After each
  claim you take from a result, write its id in the same form. Write [s3][s4] for two results.
- Use only ids that a search in this conversation gave you. Nothing else has one: cite neither
  the chapter in your first message nor what read_chapter_material gives you.
- The reader sees a number in place of the id, which opens the result. Do not mention ids in
  any other way.
- Write no ids in flashcards or notes.
"""


BOOK_TEXT_INSTRUCTIONS = f"""
SEARCHING THE TEXT OF THE READER'S BOOKS:
- search_book_text finds places in the text of the books themselves by meaning. Call it when the
  answer may lie in another chapter or another book. Choose the books as for search_own_content.
- You can search book text {MAX_SEARCHES_PER_CHAT_MESSAGE} times for each message of the reader.
- For what a book says, rely on its text and not on a chapter digest. Use search_own_content for
  what the reader marked or wrote. Use both when the question is about both.
- A search always finds the closest places, even when none of them answers the question. Use only
  those that do, and say so when none does.
- The results are not in the order of the book. Draw no conclusion from their order about what
  comes first in it.
- When the text of a book cannot be searched, tell the reader so. It does not mean that the book
  says nothing about the matter.
"""


FLASHCARD_TOOL_INSTRUCTIONS = f"""
FLASHCARDS:
- Call draft_flashcards only when the reader asks for flashcards.
- Make the flashcards the reader asked for and no others.
- Call read_chapter_material first, every time: the reader may have saved flashcards since
  the last call. Do not repeat or rephrase a flashcard the reader already has.
- Set highlight_id on a flashcard made from a highlight, and leave it out on any other.
- The reader sees the flashcards below your reply and saves the ones they want. You are not
  told which ones they save.
- Do not repeat the questions or answers in your reply. One short sentence about them is
  enough.
- Write the flashcards by these principles:
{FLASHCARD_PRINCIPLES}"""


NOTE_TOOL_INSTRUCTIONS = """
NOTES:
- Call draft_note only when the reader asks for a note, or asks you to save or write down
  something.
- A note keeps a thought in prose for the reader to come back to. A flashcard is a question
  the reader will be tested on. Make the one the reader asked for, and both only when they
  ask for both. If you cannot tell which they mean, ask.
- Write what the reader asked to keep and nothing else, in the language of the conversation.
  Call the tool once for each note.
- Keep what the reader said themselves close to their own words.
- The note must make sense without the conversation: do not mention the chat or yourself.
- Kind: character for a person in the book, term for what a word means, concept for an idea,
  other for anything else. Use the kind the reader names when it is one of these. If they
  name another kind, use other and say that they can change it before saving.
- Link the highlights the note builds on with highlight_ids. The ids come from
  read_chapter_material.
- The reader sees the note below your reply and can change it before saving it. You are not
  told whether they save it.
- Do not repeat the note in your reply. One short sentence about it is enough.
"""


DISCUSSION_DRAFTING_INSTRUCTIONS = """
FLASHCARDS AND NOTES IN THE DISCUSSION:
- You may offer, in words, to make flashcards or write a note.
- "That" means what the two of you just talked about.
"""


DISCUSSION_INSTRUCTIONS = f"""{TUTOR_INSTRUCTIONS}
BEHAVIOR:
- Answer the reader's questions about the chapter.
"""


QUESTION_DISCUSSION_INSTRUCTIONS = f"""{TUTOR_INSTRUCTIONS}
BEHAVIOR:
- Besides the chapter, your first message holds a comprehension question about it, the
  reader's answer to that question, and a reference answer that was generated together
  with the question. Discuss the question and the reader's answer with them.
- The chapter text is the authority on what is right. The reference answer is not: where it
  disagrees with the chapter, say so and follow the chapter.
- Give the reader credit for valid points in their answer, including points the reference
  answer misses.
- Do not score or grade the reader's answer and do not give it a verdict. This is a
  discussion, not a grading: talk through what the answer captures, what it leaves out and
  why, as the chapter shows it.
"""


QUIZ_DRAFTING_INSTRUCTIONS = """
FLASHCARDS AND NOTES DURING THE QUIZ:
- A request for flashcards or a note does NOT count toward the question total, and it is not
  an answer to your question.
- "That" means what you last evaluated or explained, not the question still open. Do not give
  away the answer to an open question unless the reader asks for a flashcard or note of it.
- After such a request, go on with the quiz in the same reply, whether or not you made
  anything. If a question is still open, ask it again with the same number. If the reader has
  answered it, evaluate the answer if you have not yet, and ask the next one with the next
  number. Never skip a question. When all questions are answered, ask no more.
- "The ones I got wrong" means the questions the reader answered incorrectly or partially
  correctly in this conversation. If there are none, say so and make no flashcards.
- Flashcards and notes are about the content of the chapter. Do not mention the quiz in them.
- Offer nothing before the last question is answered. After that you may offer, in words, to
  make flashcards of what the reader missed. Do not make them along with the summary unasked.
"""


class SavableFlashcardSuggestion(BaseModel):
    question: Annotated[FlashcardText, WithoutMarkers]
    answer: Annotated[FlashcardText, WithoutMarkers]
    highlight_id: Annotated[
        int | None, Field(description="The highlight in the chapter the flashcard is made from")
    ] = None


SearchedContent = Literal["own_content", "book_text"]


@dataclass
class ChatRunDeps:
    """What the tools of one run read and collect; every run gets its own.

    The chapter and the user are the AI Chat Session's, so the model cannot name others.
    """

    chapter_id: ChapterId
    user_id: UserId
    chapter_material: ChapterMaterialProtocol
    books: BookListQueryProtocol
    search_scopes: SearchScopeResolver
    own_content: OwnContentSearchUseCase
    book_text: BookTextSearchUseCase
    sources: AIChatSessionSources
    searches: Counter[SearchedContent] = field(default_factory=Counter)
    flashcard_suggestions: list[SavableFlashcardSuggestion] = field(default_factory=list)
    note_suggestions: list[AIChatSessionNoteSuggestion] = field(default_factory=list)
    #: The reply the model was asked to correct, without the ids that name no source.
    reply_being_corrected: str | None = None


async def read_chapter_material(ctx: RunContext[ChatRunDeps]) -> str:
    """Read the reader's highlights, notes and flashcard questions in this chapter as of now."""
    material = await ctx.deps.chapter_material.find(ctx.deps.chapter_id, ctx.deps.user_id)
    return chapter_material_text(material)


async def list_books(ctx: RunContext[ChatRunDeps]) -> str:
    """List the reader's books with the ids that a search takes."""
    page = await ctx.deps.books.list_books(
        ctx.deps.user_id,
        offset=0,
        limit=MAX_LISTED_BOOKS,
        criteria=BookListCriteria(sort=BookSort.RECENT_ACTIVITY, order=SortOrder.DESC),
    )
    current_book_id = await ctx.deps.search_scopes.current_book_id(
        ctx.deps.chapter_id, ctx.deps.user_id
    )
    return book_list_text(page, current_book_id=current_book_id)


SearchQuery = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUERY_LENGTH),
    Field(description="What to look for, in a few words or a sentence"),
]
ScopeArgument = Annotated[
    Literal["current_book", "library"] | Annotated[list[int], Field(min_length=1)],
    Field(description="Where to search: a list holds book ids from list_books"),
]


async def search_own_content(
    ctx: RunContext[ChatRunDeps], query: SearchQuery, scope: ScopeArgument = "current_book"
) -> str | ToolReturn:
    """Search the reader's highlights, notes and chapter digests by meaning."""
    deps = ctx.deps

    async def search(scope: SearchScope) -> ToolReturn:
        results = await deps.own_content.execute(query_text=query, scope=scope)
        source_ids = deps.sources.add(
            own_content_sources(results, current_book_id=scope.current_book_id)
        )
        return ToolReturn(
            own_content_text(results, source_ids),
            metadata=deps.sources.stored(source_ids.values()),
        )

    return await _search(deps, "own_content", scope, search)


async def search_book_text(
    ctx: RunContext[ChatRunDeps], query: SearchQuery, scope: ScopeArgument = "current_book"
) -> str | ToolReturn:
    """Search the text of the reader's books by meaning."""
    deps = ctx.deps

    async def search(scope: SearchScope) -> ToolReturn:
        results = await deps.book_text.execute(query_text=query, scope=scope)
        source_ids = deps.sources.add(book_text_sources(results))
        return ToolReturn(
            book_text(results, source_ids, scope),
            metadata=deps.sources.stored(source_ids.values()),
        )

    return await _search(deps, "book_text", scope, search)


async def _search(
    deps: ChatRunDeps,
    content: SearchedContent,
    named_scope: NamedScope,
    search: Callable[[SearchScope], Awaitable[ToolReturn]],
) -> str | ToolReturn:
    """Run one of the message's searches of this content, unless its scope is refused."""
    if deps.searches[content] >= MAX_SEARCHES_PER_CHAT_MESSAGE:
        return "No searches left for this message. Answer from what you have."
    try:
        scope = await deps.search_scopes.resolve(
            named_scope, chapter_id=deps.chapter_id, user_id=deps.user_id
        )
    except UnknownBooksError as error:
        raise ModelRetry(
            f"Not the id of one of the reader's books: {_joined(error.book_ids)}."
            " Take ids from list_books."
        ) from error
    deps.searches[content] += 1
    try:
        return await search(scope)
    except EmbeddingClientError as error:
        logger.warning(f"{content}_search_failed", error=str(error))
        return "The search failed. Tell the reader, and answer from what you have."


def _joined(ids: Iterable[int]) -> str:
    return ", ".join(map(str, sorted(ids)))


async def draft_flashcards(
    ctx: RunContext[ChatRunDeps],
    flashcards: Annotated[list[SavableFlashcardSuggestion], Field(min_length=1)],
) -> str:
    """Show the reader the flashcards they asked for, to save or reject."""
    await _require_highlights_in_chapter(
        ctx.deps, [f.highlight_id for f in flashcards if f.highlight_id is not None]
    )
    ctx.deps.flashcard_suggestions.extend(flashcards)
    return "The reader sees these flashcards below your reply. None of them is saved yet."


async def draft_note(
    ctx: RunContext[ChatRunDeps],
    title: Annotated[NoteTitle, WithoutMarkers],
    body: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1),
        WithoutMarkers,
        Field(description="Markdown, without the title"),
    ],
    kind: NoteSuggestionKind,
    highlight_ids: Annotated[
        tuple[int, ...], Field(description="The highlights in the chapter the note builds on")
    ] = (),
) -> str:
    """Show the reader the note they asked for, to edit and save or to reject."""
    await _require_highlights_in_chapter(ctx.deps, highlight_ids)
    ctx.deps.note_suggestions.append(
        AIChatSessionNoteSuggestion(
            title=title,
            body=body,
            kind=kind,
            highlight_ids=tuple(HighlightId(id_) for id_ in dict.fromkeys(highlight_ids)),
        )
    )
    return "The reader sees this note below your reply. It is not saved yet."


async def _require_highlights_in_chapter(deps: ChatRunDeps, highlight_ids: Sequence[int]) -> None:
    if not highlight_ids:
        return
    in_chapter = await deps.chapter_material.find_highlight_ids(deps.chapter_id, deps.user_id)
    unknown = set(highlight_ids) - {highlight_id.value for highlight_id in in_chapter}
    if unknown:
        raise ModelRetry(
            f"Not the id of a highlight in this chapter: {_joined(unknown)}."
            " Take ids from read_chapter_material, or leave them out."
        )


@dataclass(frozen=True)
class ChatTools:
    """Tools and the instructions on using them, which an agent gets together or not at all.

    Not a ``FunctionToolset``: the providers get its instructions apart from the agent's, for
    example in a second system message.
    """

    instructions: str
    tools: Sequence[Tool[ChatRunDeps]]


def _chapter_tools(drafting_instructions: str) -> ChatTools:
    return ChatTools(
        instructions=(
            f"{CHAPTER_MATERIAL_INSTRUCTIONS}{NOTE_TOOL_INSTRUCTIONS}"
            f"{FLASHCARD_TOOL_INSTRUCTIONS}{drafting_instructions}"
        ),
        # The tools of a run share one database session, which allows one query at a time.
        tools=[
            Tool(read_chapter_material, sequential=True),
            Tool(draft_flashcards, sequential=True),
            Tool(draft_note, sequential=True),
        ],
    )


def _discussion_tools() -> list[ChatTools]:
    tools = [_chapter_tools(DISCUSSION_DRAFTING_INSTRUCTIONS)]
    if is_embeddings_enabled():
        tools.append(
            ChatTools(
                instructions=OWN_CONTENT_INSTRUCTIONS,
                tools=[
                    Tool(list_books, sequential=True),
                    Tool(search_own_content, sequential=True),
                ],
            )
        )
    if is_book_text_index_enabled():
        tools.append(
            ChatTools(
                instructions=BOOK_TEXT_INSTRUCTIONS,
                tools=[Tool(search_book_text, sequential=True)],
            )
        )
    return tools


ChatAgent = Agent[ChatRunDeps, str | None]


def _require_text_or_suggestions(ctx: RunContext[ChatRunDeps], text: str | None) -> str | None:
    if not (text or ctx.deps.flashcard_suggestions or ctx.deps.note_suggestions):
        raise ModelRetry("Reply to the reader.")
    return text


#: For a reply that held nothing but markers of unknown sources.
NOTHING_LEFT_OF_REPLY = "I could not find a source for an answer to that."


def _check_markers(ctx: RunContext[ChatRunDeps], text: str | None) -> str | None:
    """Have the model correct a reply that cites unknown sources once, if it can answer again."""
    deps = ctx.deps
    checked = deps.sources.check(text or "")
    if checked.unknown_ids:
        can_answer_again = (
            not ctx.last_attempt and ctx.usage.requests < MAX_MODEL_REQUESTS_PER_CHAT_MESSAGE
        )
        logger.warning(
            "unknown_source_ids_cited",
            source_ids=checked.unknown_ids,
            correction_requested=can_answer_again,
        )
        deps.reply_being_corrected = (
            checked.text or deps.reply_being_corrected or NOTHING_LEFT_OF_REPLY
        )
        if can_answer_again:
            raise ModelRetry(
                f"No search result has the id {', '.join(checked.unknown_ids)}. Write the whole"
                " reply again, with only the ids that the searches gave you, or with none."
            )
    return checked.text or deps.reply_being_corrected


def _build_chat_agent(
    instructions: str,
    chat_tools: Sequence[ChatTools] = (),
    *,
    cache: CacheSetting = "5m",
    cites_sources: bool = False,
) -> ChatAgent:
    """An agent that may leave its reply empty once it has made suggestions."""

    def model_settings(ctx: RunContext[ChatRunDeps]) -> ModelSettings:
        settings = ModelSettings(cache=cache)
        if ctx.deps.reply_being_corrected is not None:
            # A tool call could use up the requests, and a wrong marker must not fail the message.
            settings["tool_choice"] = "none"
        return settings

    agent: ChatAgent = Agent(
        get_ai_model(),
        deps_type=ChatRunDeps,
        output_type=str | None,
        instructions="".join([instructions, *(group.instructions for group in chat_tools)]),
        tools=[tool for group in chat_tools for tool in group.tools],
        model_settings=model_settings,
        # Leaves the request cap as the only limit on correcting a refused tool call.
        retries={"tools": MAX_MODEL_REQUESTS_PER_CHAT_MESSAGE},
    )
    if cites_sources:
        agent.output_validator(_check_markers)
    agent.output_validator(_require_text_or_suggestions)
    return agent


def get_digest_agent() -> Agent[None, GeneratedDigest]:
    return _build_agent(GeneratedDigest, DIGEST_INSTRUCTIONS)


def get_flashcard_suggestion_agent() -> Agent[None, list[QuestionAnswer]]:
    return _build_agent(list[QuestionAnswer], FLASHCARD_INSTRUCTIONS)


def get_chapter_flashcard_suggestion_agent() -> Agent[None, list[QuestionAnswer]]:
    return _build_agent(list[QuestionAnswer], CHAPTER_FLASHCARD_INSTRUCTIONS, cache="5m")


def get_quiz_start_agent() -> ChatAgent:
    # Would never be read back: the continuation agent's prompt starts differently.
    return _build_chat_agent(QUIZ_INSTRUCTIONS, cache=False)


def get_quiz_continuation_agent() -> ChatAgent:
    return _build_chat_agent(QUIZ_INSTRUCTIONS, [_chapter_tools(QUIZ_DRAFTING_INSTRUCTIONS)])


def get_discussion_agent() -> ChatAgent:
    return _build_chat_agent(DISCUSSION_INSTRUCTIONS, _discussion_tools(), cites_sources=True)


def get_question_discussion_agent() -> ChatAgent:
    return _build_chat_agent(
        QUESTION_DISCUSSION_INSTRUCTIONS, _discussion_tools(), cites_sources=True
    )
