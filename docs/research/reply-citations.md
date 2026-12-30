# How assistant replies can carry reliable citations

Researched 2026-12-30 against pydantic-ai 2.84.0, the version pinned in `backend/uv.lock`.

"Tested" below means a short script against the installed library with a fake model or a fake HTTP server. No real model was called.

## Conclusion

**Use source markers that the server checks.** This works with all five providers the app configures.

1. Every source the assistant can see gets a short id, such as `s3`, unique within the AI Chat Session.
2. The assistant writes `[s3]` after each claim that rests on that source.
3. The server checks every marker before the reply is shown. An unknown marker gets one retry, and is then removed.
4. The server saves the citations of each reply as its own data, with enough detail to show them later.

This guarantees that **a citation always points at a real source the assistant was given**. It does not guarantee that the source supports the claim. No approach found here does. Measure support in the evaluation instead of blocking replies on it.

**Provider features are an extra, not a base.** Of the five providers, only a direct Anthropic connection can cite text we supply through pydantic-ai. The feature is lost through OpenRouter.

## What each configured provider offers

| `AI_PROVIDER` | Native citations of our own text | Source markers |
| --- | --- | --- |
| `anthropic` | Yes, if results are sent as documents | Yes |
| `openrouter` | No. Web pages only | Yes |
| `openai` | No. The Chat API model we use cites web pages only | Yes |
| `google` | No. It cites Google Search, web fetch and files uploaded to Google's file search | Yes |
| `ollama` | None listed | Yes, but small models may follow the format less well |

Source for the middle column: [pydantic-ai's citations page](https://pydantic.dev/docs/ai/core-concepts/citations/), checked against the 2.84.0 source. The note on small models is my expectation, not a finding.

## What pydantic-ai 2.84.0 offers

**Sources with tool results.** A tool can return `ToolReturn(return_value=..., metadata=...)`. The model sees `return_value`. The `metadata` is [kept in the history and not sent to the model](https://pydantic.dev/docs/ai/tools-toolsets/tools-advanced/). Tested: metadata survives being saved as JSON and loaded again. A saved object comes back as a plain `dict`.

**Checking a reply.** An `output_validator` can raise `ModelRetry` to send the reply back with a reason. The chat already uses both, for empty replies and for unknown highlight ids. The chat does not stream, so a reply can be checked in full before anyone sees it.

**Structured output beside free text.** There are three ways:

| Way | Fit |
| --- | --- |
| Output type `[str, Model]` | Poor. The model returns one or the other, not both |
| A model with a `text` field and a `citations` field | Possible on every provider, but the whole reply becomes tool arguments or JSON. It also [turns native citations off](https://pydantic.dev/docs/ai/core-concepts/citations/) |
| Plain text, plus data that tools collect in the run's `deps` | Good. Flashcard and Note Suggestions already work this way |

Markers in plain text fit the third way: tools collect the sources, and the text refers to them.

**A `Citation` type.** Text parts have a `citations` field, filled in from what the provider returns. It has no place for our own ids or for a position in a book, so it does not replace our own record.

## The recommended approach in detail

### Give out ids

- Use short ids counted per AI Chat Session (`s1`, `s2`), not database ids. They are easy to copy, and a wrong one cannot match another user's data.
- Never reuse an id in a session. Old tool results are sent again with every message, so a later reply may cite an earlier search.
- Give the same source the same id when it is found twice.
- **Label the chapter text too.** Today the chapter goes into the first message as one unlabelled block, so there is nothing to cite. It is also cut at 10,000 characters. Most questions are about the chapter, so its text needs ids per stretch of text.
- Give the Highlights and Notes from `read_chapter_material` ids in the same scheme. Today it shows highlight ids and no note ids.
- Escape anything in a source that looks like a marker. Book text is untrusted, and a book may contain `[s3]`.

### Check the markers

| Case | Detection | Action |
| --- | --- | --- |
| Marker names no source | The id was never given out in this session | Retry once with the list of valid ids, then remove the marker and log it |
| Malformed marker, such as `[s3, s4]` | A tolerant parser | Normalize it if the meaning is clear, otherwise treat as unknown |
| Tool was called, but the reply has no marker | Count the markers | Log it. Do not force one: "I found nothing" needs no citation |
| Marker inside a Flashcard or Note Suggestion | The same parser on the tool's arguments | Remove it |
| Source has been deleted since | Look the source up when showing the reply | Show the saved title and quote, without a link |

Three facts about retries, all tested:

- **The default is one output retry, and a second failure raises an error.** The validator must therefore remove bad markers on its last attempt (`ctx.last_attempt`) and never fail the reply.
- **A retry counts against the limit of 6 model requests per message.** At the limit, the retry fails with `UsageLimitExceeded`. Skip the retry when no request is left.
- **The rejected reply stays in the message history,** followed by the retry prompt. If the validator edits the text instead, the history keeps the unedited text. So the history cannot be shown to the user as it is.

### Check that the source supports the claim

Three separate questions hide here:

| Question | How to check | When |
| --- | --- | --- |
| Does the source exist? | Marker check | Every reply |
| Does it support the claim? | A model or an entailment classifier compares the sentence with the source | In the evaluation, on a sample |
| Did the model really use it? | No practical check found | Accept |

Published results show why the second check matters and why it should not be a gate:

- In the ALCE benchmark (2023), even the best models [lacked complete citation support 50% of the time](https://arxiv.org/abs/2305.14627) on one dataset. Current models are probably better, but I found no comparable recent figure.
- ALCE's automatic check agreed with human judges [85.1% of the time for citation recall and 77.6% for precision](https://arxiv.org/pdf/2305.14627). As a live gate, a check like that would reject many good citations. It would also add a model call to every reply.
- One study found that [up to 57% of citations were not faithful](https://arxiv.org/abs/2412.18004): the model had not relied on the source it cited, even where the source was correct.

**An option between the two is quotes.** The assistant gives a few exact words with each marker, and the server looks for them in the source. This is cheap, works with every provider and lets a citation highlight the right words. It proves the words exist, not that they support the claim, and it costs output tokens. Leave it out at first, and add it if the evaluation shows citations pointing at the wrong place.

What helps the user most is making a check easy: show the quoted source and open it in the book.

### Keep citations in old sessions

**There is no way to view an old session today.** The API can start a session and send a message, but has no endpoint that returns a stored one, and the browser holds the messages only while the dialog is open. Citations in old sessions need that endpoint first.

**Save a separate record for each reply**: the text as shown, plus its citations. Do not rebuild it from `message_history`, because that history:

- holds rejected replies and unedited text, as described above
- opens with a prompt that holds the whole chapter
- may later be shortened to save tokens, which would remove the sources
- is in pydantic-ai's format, which belongs to the library

Each saved citation should hold:

| Field | Purpose |
| --- | --- |
| Marker id | Ties it to the text |
| Kind and id of the source | Link to the Highlight, Note, Chapter Digest or Book |
| Book and Chapter ids, start and end xpoints | Open the place in the Web Reader. The xpoint is the canonical position |
| Book title, Chapter title and a short quote | Still readable after the source is deleted |

Do not save the id of an index row for book text. Those rows are replaced when the book is indexed again, while xpoints stay valid.

Keep the ids and sources in the tool result's `metadata` as well. The server needs them to check markers when the session continues.

Remove the markers when a reply is saved as a Note. The chat has that button, and `[s3]` means nothing outside the session.

## What Anthropic's citations would add

Anthropic's API can cite documents and search results we send. Its documentation says that citations are [guaranteed to contain valid pointers](https://platform.claude.com/docs/en/build-with-claude/citations), that quoted text does not count as output tokens, and that in its own tests the feature cites relevant quotes more often than prompting does. This still does not guarantee that the quote supports the claim.

It would add sentence-level quotes and remove the need for marker checks. With pydantic-ai 2.84.0 it works like this:

- The tool returns each source as a text document, and the agent gets the `Citations()` capability. Tested: the request marks each document as citable, and the reply's text parts carry the quotes.
- **Our source id is lost.** pydantic-ai sends no title or id with the document. Tested: the citation holds the quote and the document's position in the request. We would have to match one of these back to our source.
- Anthropic's separate [search result blocks](https://platform.claude.com/docs/en/build-with-claude/search-results) do carry a source id, but pydantic-ai [does not support citing them](https://pydantic.dev/docs/ai/core-concepts/citations/).
- **It can leak into tool arguments.** pydantic-ai warns that smaller models often write citation markup into the arguments of tools they call, about half the time in its tests with summaries. Our note and flashcard tools take exactly that kind of text.
- Document citations stay in saved history, but are not sent back to the model in later turns.

### Does it survive OpenRouter?

**Not on the path the app uses.** `OpenRouterModel` calls OpenRouter's Chat Completions API.

- That API's [schema](https://openrouter.ai/openapi.json) has no field to turn citations on for a file or a tool result. Its reply annotations cover web pages and parsed files.
- Tested: with `Citations()` on, the request to OpenRouter contains no citation setting, and the documents become plain text. There is no error, so the feature disappears silently.

**Perhaps on another path.** OpenRouter also has an [Anthropic-style Messages API](https://openrouter.ai/docs/api/api-reference/anthropic-messages/create-a-message), whose schema includes citable documents and search results. Whether real replies carry citations is unverified, and testing it needs a paid call. It would also mean a different model class for Claude models only.

**Recommendation:** do not build this now. If the evaluation shows that Claude's marker citations are poor, add it behind the same saved record, so that the chat shows both the same way.

## Alternatives rejected

| Approach | Why not |
| --- | --- |
| Anthropic citations as the base | One provider of five, and lost through OpenRouter |
| The whole reply as structured output | Puts prose inside JSON, and turns native citations off |
| A separate `cite` tool | Citations are not tied to a place in the text, and it costs a model request |
| A second model call that adds citations afterwards | Slower, and it finds a source that fits, not the one used |
| The assistant writes links or titles itself | Nothing to check them against, and easy to invent |
| Listing every search result as a source | Shows what was found, not what was used |

## What this means for the open decisions

- **Data model (#1558):** each stored piece of book text needs start and end xpoints, and its Book and Chapter.
- **Search tool (#1559):** results carry session-wide source ids. The chapter in the first message needs ids too. Decide how the 6-request limit covers searches plus one retry.
- **Chat prototype (#1560):** design for a deleted source, for several markers on one sentence, and for a reply with none.

## Not verified

- How reliably each configured model follows the marker format. This needs real calls and is the main risk of the recommendation, above all with Ollama models and in Finnish.
- Whether OpenRouter's Messages API returns citations.
