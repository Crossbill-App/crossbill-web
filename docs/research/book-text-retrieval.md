# How to chunk, enrich and search the text of Books

Researched in December 2026. "Chunk" is used here as the generic search term for
one indexed piece of a Book's text; the glossary has no name for it yet.

Each claim is marked by where it comes from:

- A linked claim was read in that source.
- **Ours** means measured on our own data or hardware.
- **Inference** means reasoning, not a measurement.

## Conclusion

Start with this, then change one thing at a time:

1. **Chunk on structure.** Merge whole paragraphs up to about 400 tokens. Never
   cross a Chapter boundary. Split an over-long paragraph between sentences. No
   overlap.
2. **Search small, read larger.** Store each chunk's place in the Book. When a
   chunk is found, add its neighbours at read time and give the model the text
   in book order. This needs no second index.
3. **Embed a short breadcrumb** (Book title, Chapter path) with the text if it
   wins in our own test. It costs almost nothing. Do not embed the surrounding
   text. Try a model-written context line only after the cheaper steps.
4. **Keep everything else in columns.** Place, Chapter, language and versions are
   for filtering and citing, not for embedding.
5. **Vector search first, lexical search as a measured addition**, with one
   Postgres text search configuration per language, combined by rank.
6. **Expect the largest single gain from reranking** the best 30 to 50 chunks.
   Its problem is delay, not quality.
7. **Search Chapter Digests beside the text, never as a gate** in front of it.
8. **pgvector is not a constraint at this size.** The whole library is about
   13,000 chunks of 400 tokens. Search inside one Book can be exact.

The evidence is thin in two places. Almost no study uses Finnish, and the ones
on whole books use novels, not modern non-fiction. That is why the list of
variants at the end matters more than any single number here.

## Size of the problem

**Ours.** We counted tokens on Highlights, as a sample of book text, with the
XLM-RoBERTa tokenizer of `bge-reranker-v2-m3`, which we assume matches bge-m3's.

| | Characters per token |
|---|---|
| English (599 Highlights) | 4.22 |
| Finnish (350 Highlights) | 4.07 |

Finnish is nearly as cheap as English with this tokenizer. The library's 21.1
million characters are therefore about 5 million tokens. An average Book is
about 115,000 tokens and the longest about 270,000.

| Chunk size | Chunks in the library |
|---|---|
| 400 tokens (about 1,650 characters) | about 13,000 |
| 200 tokens | about 25,000 |
| 100 tokens | about 50,000 |

Embedding it all once with bge-m3 at
[$0.01 per million tokens](https://openrouter.ai/baai/bge-m3) costs about
**$0.05**. Re-embedding to test a variant is cheap, so the cost of embedding
should not decide the design.

## Chunk size and boundaries

### What was measured on books

[Beyond Chunk-Then-Embed](https://arxiv.org/html/2602.16974v1) (2026) searched
inside single books: 100 public-domain titles, 3,000 questions. Scores are
DCG@10, higher is better.

| Chunking | Jina-v3 | E5-large |
|---|---|---|
| Boundaries chosen by a language model | **0.564** | **0.550** |
| Paragraphs | 0.457 | 0.466 |
| Fixed, 256 tokens | 0.435 | 0.436 |
| Groups of 5 sentences | 0.388 | 0.406 |

The same paper found no advantage for model-chosen boundaries when searching
across a corpus of ordinary documents. There, paragraph and fixed chunks were
best and close to each other.

The [original study of that method](https://arxiv.org/html/2406.17526v1), on the
same books, compared it with a recursive splitter: 450-token target, 399 tokens
on average, splitting at paragraphs first.

| Chunking | Average tokens | DCG@10 | Recall@10 |
|---|---|---|---|
| Boundaries chosen by a language model | 334 | 60.99 | 73.58 |
| Recursive | 399 | 53.25 | 68.62 |
| Single paragraphs | 79 | 47.72 | 59.34 |
| Embedding-based "semantic" chunking | 185 | 43.14 | 58.21 |

Two lessons:

- **A single paragraph is too small in fiction.** The authors put the low
  average down to dialogue. Merge paragraphs.
- **Good boundaries are worth more than clever embedding.** Model-chosen
  boundaries win inside a book, but a model must read every Book to place them.
  Paragraph merging is the cheap approximation. Keep the model for later.

### Size

Results disagree, for a reason worth knowing.

- [Rethinking Chunk Size](https://arxiv.org/html/2505.21700v2) found that on
  books and film scripts, Recall@5 rose from 0.108 to 0.270 as chunks grew from
  64 to 1,024 tokens. But five large chunks hold sixteen times the text of five
  small ones.
- [SitEmb](https://aclanthology.org/2026.acl-short.5.pdf) held the amount of
  returned text equal. On book plots, recall then **fell** as chunks grew.

**So compare sizes at an equal number of returned tokens, never at equal k.**
200 and 400 tokens are the sizes to test. **Inference:** 400 is the safer start,
because it is close to the best average sizes on whole books above.

### Overlap

Start with none.

- [A 2026 study](https://arxiv.org/pdf/2601.14123) on Wikipedia questions found
  no measurable benefit from overlap, only a larger index.
- [Chroma's evaluation](https://www.trychroma.com/research/evaluating-chunking)
  (five corpora, no books) got recall 89.5 at 400 tokens without overlap and
  88.1 with 200 tokens of overlap, using a strong model. With a small model
  overlap did help.

Overlap also makes citing harder: the same sentence comes back in two chunks.

### Structure

[Does Document Structure Help Dense Retrieval?](https://arxiv.org/pdf/2610.10170)
(2026) is the cleanest experiment found, because it includes placebos. The text
is English Wikipedia and research papers, **not books**. Scores are a
coverage-based nDCG@10.

| Variant | Wikipedia | Papers |
|---|---|---|
| Fixed chunks | 0.362 | 0.098 |
| Fixed chunks + model-written context | 0.391 | 0.114 |
| Cut at section boundaries | 0.403 | 0.117 |
| Cut at sections + real heading path | **0.413** | **0.125** |
| Cut at sections + shuffled heading path | 0.403 | 0.109 |
| Find the section first, then the chunk | 0.381 | 0.111 |

Cutting at real boundaries gave more than any added text.

### Search small, return larger

No controlled study of this on books was found. The nearest evidence:

- [DOS RAG](https://arxiv.org/pdf/2506.03989) retrieved 100-token chunks up to a
  token budget and **put them back in document order**. This matched or beat more
  elaborate systems on three long-text benchmarks, including NarrativeQA.
- [One test on a novel](https://arxiv.org/pdf/2401.07883) in Portuguese found
  single sentences with a window around them about 24% **worse** than plain
  chunks. The authors point out that their questions were written from the plain
  chunks, which favours those, and that single sentences full of the same names
  are ambiguous.

**Inference:** widening is safe if the searched unit is already 200 to 400
tokens. Because each chunk knows its Character Offsets, how much to widen stays
a read-time choice and can be tested without re-embedding.

### Late chunking

This embeds a long text first and pools chunks afterwards. It is ruled out for
bge-m3. It relies on [averaging token vectors](https://arxiv.org/html/2602.16974v1),
while bge-m3's dense vector is
[the state of one special token](https://arxiv.org/html/2402.03216v4). In
[a test on medical text](https://arxiv.org/html/2504.19754v1), bge-m3's nDCG@5
with fixed chunks fell from 0.246 to 0.070. Even with suitable models, the first
study above found that it hurt search inside one book for most of them.

## Enrichment: text added before embedding

| Added text | Best evidence | Cost for our library |
|---|---|---|
| Heading path | +0.010 and +0.008 nDCG over structural cuts, in the table above | about $0.003 |
| Document title and metadata | Context@5 from 27% to 62% [on company filings](https://arxiv.org/html/2601.11863v1) with bge-m3 | about $0.003 |
| Raw surrounding text | bge-m3 Recall@10 **fell from 42.6 to 9.5** [on one novel](https://aclanthology.org/2026.acl-short.5.pdf) | up to a few times the embedding cost |
| Model-written line | Mixed, see below | about $3 to $17 or more |

**Breadcrumb.** The company-filings result is not a forecast for Books. Those
filings are nearly identical to each other, and the questions name the company
and year. It suggests the breadcrumb helps most when a question names a Book.

There is a cost: the same study found that a prefix makes chunks of one document
more alike. **Inference:** this can push results towards one Book, and it moves
similarity scores, so every score threshold must be set again. Author names
probably help only questions that name the author. Test title and Chapter path
first.

**Model-written line.**
[Anthropic reports](https://www.anthropic.com/research/contextual-retrieval)
that failed retrievals in the top 20 fell from 5.7% to 3.7%, and to 2.9% with
lexical search added. That is a vendor's own benchmark, from 2024. Two later
results are weaker:

- On the novel above, bge-m3 with a summary written by GPT-4o went from 42.6 to
  41.8 in Recall@10.
- In the structure study, model-written context on fixed chunks did worse than
  simply cutting at sections.

**Cost estimate (ours, not a bill).** 13,000 chunks, 100 tokens written for
each, Claude Haiku 5.5 at [OpenRouter prices](https://openrouter.ai/api/v1/models)
of 30 December 2026:

- One Chapter as cached context: about $3.
- The whole Book as cached context: about $17 or more. Cost grows with the
  square of Book length.

This assumes prompt caching works as priced, which we did not test. The larger
cost is upkeep: a new prompt or model means generating and embedding everything
again.

## Metadata: what goes where

Rule: **embed only what helps match meaning. Everything used to filter, order or
cite is a column.** Changing a column is an update. Changing embedded text means
embedding again.

| Data | Column | In embedded text | Used for |
|---|---|---|---|
| User, Book | yes | no | Access, "this Book" and "whole library" |
| Book title | on the Book | candidate | Questions that name a Book |
| Chapter | yes | candidate (its path) | Filtering, citing |
| Author | on the Book | probably not | Filtering |
| Start and end xpoint | yes | no | The exact place to cite |
| Start and end Character Offset | yes | no | Order, neighbours, hiding unread text |
| Language | on the Book, copied if indexed by it | no | Lexical search configuration |
| Chunker, enrichment and model version | yes | no | Knowing what to rebuild |
| Hash of the embedded text | yes | no | Skipping unchanged work |

Notes:

- Store the chunk's own text apart from the breadcrumb. A citation must quote
  the Book, not text we added.
- Keeping unread text out of answers is then a comparison of Character Offsets
  in the `WHERE` clause. It needs nothing in the embedding.
- Whether a Book is fiction is a property of the Book, not of a chunk.
- Reading state changes all the time. Join to it at query time, never copy it
  onto chunks.

## Lexical search in Postgres

### Is it worth adding?

| Source | Text | Result |
|---|---|---|
| [bge-m3 paper](https://arxiv.org/html/2402.03216v4) | Finnish Wikipedia, nDCG@10 | BM25 45.8; dense 78.6; dense + bge-m3's own sparse vectors 79.7 |
| Same | Questions in another language than the text, Finnish, Recall@20 | dense 67.8; sparse 41.2; both 68.4 |
| [One novel](https://arxiv.org/pdf/2401.07883) in Portuguese | MRR@10 | Older dense model 0.565; hybrid 0.758; BM25 0.879 |

The novel's questions were generated from its chunks, so they repeat its words.
That favours BM25. **Inference:** expect a small average gain, concentrated in
names, rare terms and remembered wording. Lexical search cannot connect a
Finnish question to English text; vectors must do that.

### Finnish

Postgres [includes a Finnish Snowball stemmer](https://www.postgresql.org/docs/current/textsearch-psql.html),
so `to_tsvector('finnish', ...)` works as shipped. Stemming matters far more in
Finnish than in English. In
[a study on Finnish newspapers](https://www.phil.uu.nl/ozsl/articles/rijkede01.pdf)
(2002, only 30 topics):

| Finnish index | Mean average precision |
|---|---|
| Plain words | 0.2545 |
| Stemmed | 0.3308 |
| Compounds split, then stemmed | 0.3633 |
| 5-character sequences | 0.3762 |

For English, stemming added about 4%. The further gain from splitting compounds
over stemming was not statistically significant, so start with the stemmer.

Better Finnish analysis exists but costs upkeep.
[dict_voikko](https://github.com/Houston-Inc/dict_voikko) plugs a Finnish
dictionary into Postgres, but its last commit is from 2018. We did not check
whether it works on Postgres 18.

Select the configuration by `Book.language`. That column can be empty, so decide
what happens then; `simple` (no stemming) is the neutral choice.

### Ranking and combining

- Postgres's own ranking functions
  [use no global information](https://www.postgresql.org/docs/current/textsearch-controls.html).
  They do not know that a rare word matters more than a common one. This is not
  BM25.
- [pg_textsearch](https://github.com/timescale/pg_textsearch) adds real BM25
  using the same language configurations, for Postgres 17 to 19. It must be
  preloaded by the server and is not in the pgvector image, so it means a custom
  image. Consider it only if lexical search proves its worth first.
- **Reciprocal rank fusion** adds `1 / (60 + rank)` from each list.
  [The original paper](https://cormack.uwaterloo.ca/cormacksigir09-rrf.pdf)
  found 60 near-optimal and not critical. It needs no score scaling, so it is
  the right first test.
- A **weighted sum of normalised scores** beat rank fusion in
  [a later analysis](https://arxiv.org/pdf/2210.11934) and needed only a small
  set of labelled queries to tune. It is the second test, once we have
  judgements.

## Reranking

**Ours, on Notes, Highlights and Chapter Digests, not Book text:**

| Method | nDCG@10 | P@10 | Time per query |
|---|---|---|---|
| Vector search only | 0.715 | 0.819 | - |
| `bge-reranker-v2-m3`, 50 candidates per type | 0.817 | 0.897 | 4.9 s on a desktop GPU |
| Language model orders the list (qwen3 14B) | 0.802 | 0.906 | about 35 s |

The same reranker added 0.04 to 0.06 nDCG to every variant in the
[structure study](https://arxiv.org/pdf/2610.10170), so the gain should carry
over to Book text. More candidates are not always better:
[rerankers get worse](https://arxiv.org/html/2411.11767v1) beyond some depth.
Test 30 and 50.

In a chat the assistant is itself a reader. It can ignore a weak chunk or search
again. On full novels, a model that
[searched repeatedly beat a single search](https://arxiv.org/pdf/2601.09723) for
nearly all the models tested. **Inference:** a separate reranker may add less to
the final answer than to the ranking score. Measure both.

## Chapter Digests first?

Search them, but do not let them decide which Chapters are searched.

- Finding the section first and then the chunk **lost** to direct search in the
  structure study. The right section was found only 60 to 68% of the time on
  Wikipedia, and 17 to 20% on papers. A wrong first step cannot be repaired.
- [RAPTOR](https://arxiv.org/html/2401.18059v1) searched summaries and text
  *together* and gained on questions about whole stories, with a small 2020-era
  model reading the results.
- [DOS RAG](https://arxiv.org/pdf/2506.03989) repeated the comparison with
  stronger models. Original text beat summaries.

Digests suit broad questions ("what does this Book say about X?"). Text suits
exact ones, and only text can be quoted. Mark which is which in the results.

## pgvector at this size

**Ours.** Throwaway container: Postgres 18.4, pgvector 0.8.6, 2 CPUs, 2 GB of
memory, 52,800 random 1,024-dimension vectors in 44 Books, warm cache. This is
four times the chunks we expect at 400 tokens. It is not production hardware.

| Query, 50 results | Time |
|---|---|
| One Book, exact, with an index on `(user_id, book_id)` | 4 to 8 ms |
| Whole library, exact, no vector index | 170 to 215 ms |
| Whole library, HNSW, `ef_search` 200 | 4 to 21 ms |

The table took 283 MB and the HNSW index 413 MB, built in 42 seconds. Random
vectors say nothing about how many true neighbours HNSW misses.

What follows, with behaviour from the
[pgvector documentation](https://github.com/pgvector/pgvector):

- **Filters apply after the HNSW scan.** With a narrow filter the scan can return
  too few rows. Iterative scans fix this by continuing, up to 20,000 visited
  rows by default. The app's semantic search already turns them on.
- **For one Book, skip HNSW.** Use a composite B-tree on `(user_id, book_id)`.
  The search is then exact, so nothing is missed. The planner chose this path
  itself in our test. The current table has separate indexes on the two columns.
- **For the whole library, use HNSW** and check it against an exact search. Even
  the exact search is usable at this size, so it makes a good reference in tests.
- Hiding unread text is one more filter. Inside one Book it costs nothing.
- `halfvec` halves vector storage. It is not needed yet.
- **pgvector 1.0.0 came out on 8 December 2026.** Iterative scans are on by
  default for HNSW, and queries that filter on distance need the filter outside
  a materialized CTE. Our Compose file uses the floating `pg18` image tag, so
  check this before the image is next pulled.

## The alternative: no search at all

An average Book fits in a modern model's context.
[Anthropic advises](https://www.anthropic.com/research/contextual-retrieval)
simply including everything below 200,000 tokens. On full novels that fit the
model's context, the whole text beat single search by 10.9 points and repeated
search by 4.4, [on average](https://arxiv.org/pdf/2601.09723).

It does not replace search here. It cannot cover the library, it puts unread text
in front of the model, and it is slow and costly for each new Book: about $0.23
of input for an average Book at Claude Sonnet 5.6's $2 per million tokens, before
caching. It is an excellent **upper bound** for questions about one Book.

## Variants to measure

Change one thing at a time, and keep a change only if it wins.

| # | Variant | Compared with | Question answered |
|---|---|---|---|
| 0 | Fixed 400 tokens, no overlap, bare text, bge-m3 | - | Baseline |
| 1 | Merged paragraphs within a Chapter, about 400 tokens | 0 | Do real boundaries help? |
| 2 | The same at about 200 tokens | 1 | Which size? |
| 3 | + breadcrumb: Book title and Chapter path | best of 1, 2 | Does cheap enrichment help? |
| 4 | + lexical search, rank fusion | best so far | Names and exact terms? |
| 5 | + reranking of 30, then 50 | best so far | Is the gain worth the delay? |
| 6 | + Chapter Digests searched in parallel | best so far | Do broad questions improve? |
| 7 | + model-written line, on a few Books only | best so far | Is it worth $3 or more and the upkeep? |
| R | Whole Book in the prompt, no search | final answers only | How far are we from the ceiling? |

Compare embedding models on variant 1, so that boundaries do not blur the result.

Rules that keep the comparison fair:

- **Return the same number of tokens** in every variant, for example 4,000.
- **Score by place.** Record the answer as a range of Character Offsets, and
  count how much of it was returned. The same questions then work for every
  chunking, with no new judging.
- **Hide added text from the judge.** In
  [one small study](https://arxiv.org/pdf/2608.00824), agreement between two judge runs
  collapsed from 0.45 to 0.04 (kappa) when the text they saw lacked the prefix
  that had been searched. Show the same Book title and Chapter for every variant.
- **Report groups apart:** English, Finnish, question and Book in different
  languages; fiction, non-fiction; one Book, whole library. With 8 Finnish Books,
  read the Finnish numbers as a hint, not proof.

## What remains uncertain

- No study of Finnish books was found. The Finnish evidence is Wikipedia and
  2002 newspapers.
- Book studies use novels, many of them old and well known. Models may remember
  them.
- The size of the breadcrumb's gain on Books is unknown.
- Widening a found chunk with its neighbours has no controlled test on books.
- Token counts come from Highlights, and timings from random vectors.
