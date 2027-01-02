# ADR-0006: An index of the text of Books

- **Status:** Accepted
- **Date:** 2027-01-02
- **Applies to:** `backend/`
- **Depends on:** ADR-0002 (semantic search), ADR-0004 (xpoints and Locators)

## Context

The assistant should answer questions from the text of the user's Books and cite
the places it used. The `embeddings` table holds one vector for each Highlight,
Note and Chapter Digest. A Book is far too long for one vector, so its text has to
be cut, and each piece needs a place in the Book that a citation can open.

## Decision

### Chunks and Text Indexes

A **Chunk** is whole paragraphs of one Chapter and one file of the EPUB, merged to
about 200 tokens. A longer paragraph is split between sentences, and a longer
sentence between words. A **Text Index** is all Chunks of one Book, made together.

- No Chunk crosses a file of the EPUB, because such a range has no Locator and a
  citation of it could not be opened. Measured on 53 questions with an answer, this
  rule lost none.
- A Chunk holds the Book's own words only. Titles, authors and Chapter names are
  joined when they are needed, and are not part of the embedded text.

### Two tables of their own

| `text_indexes`, at most one per Book | `chunks` |
|---|---|
| Book, the key | Book, which names the Text Index |
| Chunking version | User, copied to filter by |
| Offsets version | Chapter, `NULL` before the first one |
| Model name and model version | Start and end xpoint and Character Offset |
| When it was indexed | Text and vector |

Chunks are not rows of `embeddings`, for three reasons:

- They would be most of that table. pgvector applies filters after its index scan,
  so they could push Notes and Highlights out of a search.
- A Chunk has no source row to be keyed by.
- Chunks are replaced with their whole Book, not one at a time.

Both tables go with their Book through foreign keys. `chunks.user_id` is a copy
without a foreign key: the Text Index already takes its Chunks with it. There is no vector index. Search is exact until searching a whole
library takes more than about half a second.

### When a Book is indexed

A Book needs indexing when it has no Text Index, or when the chunking version,
offsets version, model name or model version of the one it has is not the current
one. It is then indexed again as a whole. One transaction replaces the old Text
Index, so a failure leaves the old one.

**One background job** indexes every Book that needs it, one at a time, and commits
each. App start and every new Book enqueue it under one fixed key. It looks for more
Books until none is left.

- **Chapters are placed anew** from their xpoints, not read from their stored
  offsets. After a change of the counting rule, the job that recomputes offsets may
  not have reached the Book yet.
- **A Book without Chapters waits.** An upload commits the Book before its Chapters.
- **No transaction is open while a Book is embedded**, since that can take minutes.
  The Book is locked before the write, and if it was deleted in the meantime nothing
  is written.
- **A Book that fails** is logged and tried again at the next run, not in this one.
- **No time limit.** The job can run for hours on a slow machine, so it has a
  heartbeat instead. If the process is killed, the job keeps its key until the
  heartbeat has been missing for five minutes. It is then run again, up to 100 times,
  because the queue counts every restart of the app during the job as an attempt.

### How the assistant searches

- **Only Text Indexes of the current embedding model are searched.** A Book named in
  the scope without one is reported as not searchable, which is not the same as
  finding nothing. A search of the whole library says how many Books were left out.
- **The closest Chunks are returned up to about 8,000 tokens**, with no score cutoff.
  The assistant is told that they may not answer the question.
- **Chunks of one Chapter come together, in reading order**, and the Chapter with the
  closest Chunk comes first.
- **A citation holds xpoints, never the id of a Chunk**, because indexing a Book again
  replaces its Chunks. The xpoints open the Web Reader at the cited place.
- **The search of Own Content and this one resolve their scope in one place**, which
  refuses ids that are not the user's Books.

### The operator opts in

`BOOK_TEXT_INDEX_ENABLED` is off by default. The index sends the whole text of every
Book to the embedding provider, which can cost money and is more than semantic search
sends. The app refuses to start with the flag on and no `EMBEDDING_PROVIDER`.

Logs hold ids, counts and times, never titles, text or search queries. For the same
reason the database engine leaves the parameters of a failed statement out of its
error, and Sentry gets no local variables.

## Rejected

- **One job for each Book.** It needs progress tracking, and one key for each Book to
  avoid indexing it twice. One job with one key needs neither.
- **Updating Chunks when offsets are recomputed.** Indexing the Book again is simpler,
  and the counting rule rarely changes.
- **Copying titles and Chapter names into the embedded text.**

## Consequences

- After a change of the embedding model, a Book cannot be searched until it has been
  indexed again.
- A Book uploaded in the moment the job ends waits for the next app start or new Book.
- If the embedding provider is away, every waiting Book fails once in that run.
- A Chunk whose start or end no xpoint can name fails its whole Book. None of the 52
  EPUBs it was tried on has one.
