# ADR-0002: Semantic search over content embeddings

- **Status:** Accepted
- **Date:** 2026-08-03
- **Applies to:** `backend/`
- **Depends on:** ADR-0001 (read models and query services)

## Context

The app accumulates natural-language content across modules — notes
(`title` + `body`), highlights (`text`), and chapter digests
(`summary` + `keypoints`). The only cross-content retrieval today is
Postgres full-text search on highlights (`text_search_vector`, a `TSVECTOR`
in the `reading` module). That is lexical and single-type; it cannot answer
"what else in my library bears on this idea" across books, across content
kinds, or across languages.

We want semantic retrieval: nearest-neighbour search over dense embeddings, so
a Finnish reflection can surface a related English highlight, and a note can
rank against a digest on the same axis. The reading data is mixed
Finnish/English, and **there is no per-unit language field** — language lives
only on `book`. Model-per-language routing is therefore impossible; a single
multilingual model is the only coherent choice.

There is no existing embedding/vector code, no domain-events bus (use cases
enqueue background jobs explicitly), and a working async batch-job pipeline
(`JobBatch` + SAQ, the chapter-digest generation flow) that this feature reuses
wholesale.

## Consistency model

**This section is the load-bearing one.** An embeddings table is a copy of text
that lives in other modules, and every hard question in this design — foreign
keys, orphans, what the read path filters, which modules end up coupled —
follows from one decision: *how exact is the copy required to be?* Answering it
first is what keeps the rest of the design from being discovered a piece at a
time.

1. **The index is a derived artifact, never a source of truth.** It is
   reconciled by backfill. Nothing outside the semantic slice is obliged to keep
   it exact, and no user-facing operation may fail because it is stale.
2. **The read path is authoritative.** Every hit is resolved through its source
   module during hydration, and a hit whose source cannot be resolved is
   dropped. Deleted content therefore cannot surface *regardless of index
   state*. This is a local guarantee, not one contingent on a foreign key having
   fired or a cleanup having succeeded — and it is free, because the source text
   must be fetched to render a result anyway.
3. **Hard deletes are the database's job.** Deletion frequently bypasses
   application code entirely: `BookRepository.delete` issues one `DELETE` and
   lets `ON DELETE CASCADE` clear the highlights, chapters and digests beneath
   it, so no application seam can fire. Typed FK content keys are what prune
   the index (see *Storage*).
4. **Soft deletes are cleaned up at the delete site, with the sweep as the
   backstop.** A soft delete is an `UPDATE` of `deleted_at`; the row never
   leaves the table and no foreign key can see it, so it is the one case the
   database cannot prune. `HighlightDeleteUseCase` therefore removes those
   embeddings itself — one statement per batch, not a job each. Rule 2 means
   the embedding is invisible in the meantime, so this is index hygiene rather
   than a correctness requirement, and rule 1 is why the cleanup only logs on
   failure: the soft delete has already committed and the two are not one
   transaction, so raising would fail a delete that succeeded. The backfill
   orphan sweep still reconciles whatever the cleanup misses.

   The ids in a delete request are unverified caller input, and `delete_for`
   filters on `content_type` and id alone, so the cleanup is driven by the ids
   `delete_by_ids` reports it *actually* deleted. Passing the requested
   ids instead lets one user prune another's embeddings — their highlight stays
   live while their content vanishes from search until a full backfill. A
   `user_id` filter on the delete would not be enough; it cannot see ids of
   one's own from a different book.

The cross-module cost, stated plainly: **no domain module is touched, but two
source-module application commands now depend on semantic ports** — the
enqueuer for writes, the embedding repository for soft-delete cleanup. The only
other cross-module contact is
`infrastructure/semantic/content/content_source.py` reading other modules' ORM,
which ADR-0001 already sanctions.

## Decision

Introduce a **`semantic` context that lives only in `application/` and
`infrastructure/`** — no `domain/semantic/` module. An embedding row is derived
data: no invariants, no lifecycle, no aggregate. It is an asynchronously
maintained index plus its queries. Modelling it as a domain aggregate would add
a vacuous module and force the `domain-module-independence` contract to grow for
nothing.

This is infrastructure — the vector has no domain behaviour. It contrasts with
ADR-0001's "no projections, no separate read store": embeddings **are** a
derived, asynchronously-maintained projection. That is the deliberate exception
this ADR carves out, justified because the data cannot be computed inside a
request (it needs an external inference call) and is pure index, never a source
of truth.

### Model and providers

A **single multilingual model, `bge-m3` (1024-dim)**, on both environments:

- **dev:** local Ollama, `/v1/embeddings`
- **prod (Railway):** OpenRouter `baai/bge-m3`, `/api/v1/embeddings`
  (`$0.01`/M tokens, 8K context)

Both endpoints are OpenAI-compatible, so the client is one OpenAI-SDK caller
parameterised by base-URL + key + model — `EMBEDDING_PROVIDER` selects the
base-URL, nothing branches on provider in code. Using the *same* model in both
places means identical vectors and one fixed column dimension; dev and prod
remain separate data populations regardless.

New settings in `config.py`, parallel to and independent of the chat/digest
`AI_*` config (embeddings and generation will often want different providers):
`EMBEDDING_PROVIDER` (`ollama | openrouter | None`), `EMBEDDING_MODEL_NAME`,
`EMBEDDING_BASE_URL`, `EMBEDDING_MODEL_VERSION`, reusing the existing
`OPENROUTER_API_KEY`. The vector width is deliberately *not* a setting: it is
fixed by the column, so it lives in `infrastructure/semantic/dimensions.py` where
the ORM and the client's response validation both read it.

### Storage — one polymorphic table

The units are heterogeneous and span three modules, and the whole point is to
rank them against each other in one nearest-neighbour scan. So a single table
(pgvector via an Alembic `CREATE EXTENSION vector` migration), not a `vector`
column per source table:

```
embeddings(
  id,
  user_id,                 -- FK -> users ON DELETE CASCADE; ownership filter for NN search
  content_type,            -- 'note' | 'highlight' | 'digest'
  content_id,              -- id within that type (no FK: polymorphic)
  note_id, highlight_id, digest_id,   -- content keys, exactly one set
  book_id,                 -- FK -> books ON DELETE SET NULL (scope, not identity)
  embedding vector(1024),
  model_name, model_version,   -- idempotency spine
  content_hash,                -- idempotency spine
  created_at, updated_at,
  UNIQUE (content_type, content_id)
)
-- HNSW index on embedding (vector_cosine_ops); btree on user_id, book_id;
-- partial btree on each content key WHERE <key> IS NOT NULL
```

`content_type` + `content_id` is the logical key, but a polymorphic id cannot
carry a constraint, so nothing would prune an embedding whose note or digest was
deleted. Hence three nullable **content keys**, `note_id` / `highlight_id` /
`digest_id`, each a real FK with `ON DELETE CASCADE`. Exactly one is set and it
always equals `content_id`, enforced by a `CHECK`. Queries continue to use
`content_type` + `content_id`; the content keys exist only so the database can prune.

The `CHECK` tests each content key for `IS NOT NULL` *before* comparing it to
`content_id`, and that is not decoration. Comparing a NULL content key to
`content_id` yields NULL, the whole disjunction yields NULL, and SQL treats any
`CHECK` that is not false as satisfied — so the naive form admits precisely the
row the content keys exist to forbid: one that no foreign key can cascade and that
the orphan sweep, which reads the content key, cannot see either.

`book_id` is `ON DELETE SET NULL`, not `CASCADE`: it is a scoping hint, not
identity. A note can outlive the book it was linked to, so deleting that book
must clear the scope rather than drop a live note's embedding. Content that
genuinely dies with the book is cascaded by the typed content keys instead.

The content key indexes are **partial** (`WHERE <key> IS NOT NULL`), because each
is set only on rows of its own content type. The ORM declares them in
`__table_args__` with the same `postgresql_where`, rather than `index=True` on
the columns — plain `index=True` builds a same-named non-partial index, which
makes `alembic revision --autogenerate` report a diff forever and gives
`create_all` (tests, dev databases) a different shape than production.

### Slice layout

| Where | What |
| --- | --- |
| `application/semantic/content_type.py` | `ContentType` enum, shared by all layers |
| `application/semantic/idempotency.py` | The staleness rule, defined once |
| `application/semantic/protocols/` | Ports: embedding client, embedding repository, content source |
| `application/semantic/commands/` | `GenerateContentEmbeddingUseCase` (task core), `EnqueueContentEmbeddingsUseCase` (backfill) |
| `application/semantic/queries/` | `SemanticSearchHit` + query port, grouped result views + hydration port; `GlobalSearchUseCase`, `OwnContentSearchUseCase`, `RelatedContentUseCase` |
| `infrastructure/semantic/orm/` | `embeddings` table ORM |
| `infrastructure/semantic/repositories/` | Embedding repository (upsert / get_state / delete_for) |
| `infrastructure/semantic/clients/` | OpenAI-compatible embedding client (Ollama / OpenRouter by base-URL) |
| `infrastructure/semantic/content/` | Content source: `ContentType` → source ORM; text + hash; reconciliation query |
| `infrastructure/semantic/queries/` | Nearest-neighbour query adapter |
| `infrastructure/semantic/routers/` | `GET /search` (own module and tag), `GET` related, `POST` backfill |

Cross-module coupling is concentrated in exactly one accepted place:
**`content/content_source.py` reads other modules' ORM** to fetch embeddable
text. Infra cross-module ORM reads are already sanctioned by ADR-0001.

### The idempotency spine

Every write path ends in the same guard: **embed only if the row is missing or
stale**, where stale = `content_hash` mismatch OR `model_name`/`model_version`
mismatch. This single rule makes both live recalculation and backfill idempotent
and makes the three drift scenarios (flag toggled on after content existed,
content edited while off, model swapped) all resolve to one reconciliation query.

**The rule lives in exactly one module**, `application/semantic/idempotency.py`,
and both callers import it: the backfill's reconciliation filter and the job's
re-check. Both *call sites* are correct and stay —
backfill-filters-then-job-rechecks is a deliberate TOCTOU guard, since content
can change between the two and a model call is what is at stake. It is the
*rule* that must exist once. Writing it twice is not hypothetical: an earlier
implementation compared `model_name` raw while storing it coerced with `or ""`,
so with the setting unset every row read as permanently stale and re-embedded on
every job run.

The reconciliation query outer-joins the stored state but evaluates staleness in
**Python, not SQL**: `content_hash` is a SHA-256 over text assembled in
application code, and there is no portable way to recompute it in both Postgres
and SQLite. Filtering on model identity alone in SQL would miss content drift
entirely — the case where a job exhausted its retries is exactly the one backfill
exists to catch.

`GenerateContentEmbeddingUseCase` (the task core):

1. `content_source.get_embeddable(type, id)` → text + hash + `book_id`, or
   `None` if the source is gone → `repository.delete_for(type, [id])`, done.
2. `is_current(state, hash, settings)` against `repository.get_state(type, id)`;
   current → skip (no model call).
3. Else `client.embed([text])` → upsert.

Embeddable text per type: note = `title` + `body`; highlight = `text`;
digest = `summary` + `keypoints`. Because `content_hash` covers exactly this
text, edits that do not change it never re-embed — note re-tagging
(`update_content` untouched) and digest answer edits (`summary`/`keypoints`
untouched) are silently no-ops.

Staleness deliberately does **not** compare scope (`book_id`): a note whose book
links changed with its text untouched would keep a stale scope. That is
unreachable today only because `UpdateNoteUseCase` passes the note's existing
`book_ids` straight through, and the staleness check says so, so the assumption
is visible when book links become editable.

### Ingestion — reuse the `JobBatch` pipeline

Add `CONTENT_EMBEDDING` to `JobBatchType`; the `JobBatch` entity, ORM,
atomic-increment progress, and `after_process` hook are type-agnostic and need
no changes. Add `generate_content_embeddings(ctx, *, batch_id, content_type,
content_ids, user_id)` to `worker.py` with a `_build_embedding_handler(db)` (the
worker wires DI by hand), registered in both worker-settings function lists.

**Backfill is the only ingestion trigger in this ADR's scope.**
`EnqueueContentEmbeddingsUseCase` runs the reconciliation query (missing or
stale, optionally scoped to a book), creates a `JobBatch`, and enqueues one job
per **slice** of work items. Triggered manually via `POST`; it gates nothing — it
is catch-up for existing content and post-model-swap re-embeds. Batch progress is
visible for free through the existing batch views. Live enqueue-on-write has
since landed alongside it, so backfill is now catch-up and reconciliation rather
than the only way the index is populated.

A job takes a slice of ids of one content type (32) rather than a single id.
One job per unit made the unit of work match the unit of failure, which is
tidy, but it also made it the unit of *cost*: one queue round trip per unit
inside the request, and one provider request per unit in the worker, when the
embeddings API accepts many inputs per call. A slice amortises both by the
slice size. It is deliberately below the client's own per-request cap (96,
OpenRouter's limit, which the client chunks at independently): the number that
matters is how much text a local Ollama GPU is asked to hold at once, not the
provider's ceiling.

`total_jobs` counts slices, so batch progress is per slice. The cost is blast
radius — a slice fails as a unit, so one unit whose text the provider rejects
takes its slice down with it on every retry. Accepted for now, since no such
unit exists yet: the fallback (embed one at a time on the error path) is noted
as a `TODO` at the call site, and the task handler logs the slice's ids on
failure so the offender is identifiable without a code change. Note that
staleness is still decided per unit, not per slice — a slice re-embeds only its
stale members, or one drifted note would pay to re-embed 31 current ones.

What this does **not** fix is the reconciliation scan that feeds it, which still
loads every candidate unit's text into the request to hash it. Tracked
separately in issue #534.

Work items also include **orphans** — embeddings a soft-deleted highlight left
behind. They need no special delete path: the job's `get_embeddable` returns
`None` and the spine's "source missing → `delete_for`" branch prunes the row.
Only highlights can strand an embedding: notes and digests are hard-deleted
only, and their typed FK content keys cascade the row away in either race ordering
(the FK check takes `FOR KEY SHARE` on the referenced row, so a concurrent
`DELETE` either waits for the insert and then cascades it, or wins and the
insert fails on the FK, leaving the retry to resolve `None`). Sweeping for notes
and digests would be an unindexed anti-join hunting rows that cannot exist, so
the sweep is a positive lookup on `highlight_id` alone.

When an enqueue fails partway, the loop stops and **the units it never reached
are recorded as failures** rather than trimmed out of `total_jobs`. Trimming
made a backfill of 500 units that broke at item 3 terminate as "completed,
total_jobs=3", with nothing to say the other 497 were dropped.

Two backfills can **overlap**, and nothing dedups the jobs they enqueue. The
fix is to **refuse a second active backfill per user**, enforced by a partial
unique index on `user_id` over the active statuses rather than by a
read-then-insert check, which a double-tap races straight through.

Two things the guard must *not* be keyed on. Not `reference_id`: a book
backfill and a whole-library one carry different references but overlapping
content, so a per-reference guard would miss the case it exists for. And not
`CONTENT_EMBEDDING` as a whole, which a highlight upload also raises a batch
under — an upload is content arriving, not a button, and must never be refused
because a backfill happens to be running. Backfill therefore gets its own
`JobBatchType`, and the index constrains only that type.

This was first rejected on the grounds that a request dying mid-loop leaves a
batch that never terminates, locking the user out of backfill for good. That
holds only without a way back: `DELETE /jobs/batches/{id}` already cancels any
batch type, so the lockout is a button press, not a hand-edited row. The
cancel does not necessarily stop the *work* — `job_keys` is persisted after the
enqueue loop, so a batch stranded mid-loop has no keys to abort and its jobs
run on — but it clears the guard, which is what the lockout argument turns on.

Deterministic job keys were the earlier plan and are not pursued: they leave
open what `total_jobs` should count when an enqueue collapses into an existing
job, which is the never-terminating batch again from the other side. Duplicates
on the **live** enqueue path (a rapid edit-save-edit-save queuing several jobs
for one note) are accepted as-is. A generation is cheap; what justifies the
guard is the multiplier of doubling an entire library, not redundancy per se.
Tracked in issue #531.

### Read side

Both are `queries/` read use cases (ADR-0001: routers call use cases, reads
included).

- **`SearchContentUseCase(query_text, user_id, filters)`** — `client.embed` the
  query, then `semantic_search_query.nearest(vector, user_id, filters, k)`.
- **`RelatedContentUseCase(content_type, content_id)`** — reads the already
  indexed vector for that unit (no embedding call), NN search excluding self.

- **`OwnContentSearchUseCase(query_text, user_id, book_ids)`** — the assistant's
  search in an AI Chat Session. Same ranking and score floor as global search,
  scoped to one book, several or the whole library. Here a failed embedding call
  must not fail the message, so the client reports every provider failure as
  `EmbeddingClientError`, which the assistant's tool turns into an answer.

The NN adapter is user-scoped (`WHERE user_id = :u`). It does **not** join the
source tables to filter deleted content: the index stores no source state, and
joining three modules' tables into the ranking query would put cross-module
knowledge in the adapter. It does not need to — consistency-model rule 2 puts
that guarantee in hydration, where it is free.

There is deliberately **no over-fetch**. Hydration drops are rare, batched
hydration resolves every candidate up front (so a cushion would pay for itself
on every search to defend against something that should not happen), and a page
short by one in a rare race is harmless — there is no pagination cursor to
desynchronise.

Result rows carry `(content_type, content_id, book_id, score)`; the read use case
hydrates display fields through the content source, batched by content type — at
most three queries per page regardless of `k`, selecting only the columns
hydration reads rather than whole ORM entities (which would drag in
selectin-loaded relationships).

Two pgvector operational details the SQLite fallback cannot exercise, so they are
recorded here rather than discovered in production.

The first is **filtered recall**. The HNSW index is global over `embedding` while
every query filters `user_id` *after* the scan, so a single-pass scan hands back
its `hnsw.ef_search` candidates, the filter discards the ones belonging to other
users, and the query answers with the remainder — nothing at all when another
user's rows sit between the query vector and this user's. That is a total recall
failure, not a degradation, and it gets likelier as the index grows. Each query
therefore sets `hnsw.iterative_scan = strict_order` (pgvector 0.8+), which
resumes the scan until the limit is met, transaction-scoped. Measured against
0.8.6 on a 10k-row index with the searching user's rows behind that noise: 0 rows
returned without it, the full 10 with it. `strict_order` over `relaxed_order`
because relaxed returns rows slightly out of distance order and the adapter's
`ORDER BY distance, id` would not repair it — the planner takes the index's
ordering as given for the leading key.

`ef_search` is still set (four candidates per requested row, since the default 40
is below the 50 the router allows), but it is now a first-pass seed rather than
the thing recall depends on. What the iterative scan does *not* fix is
`hnsw.max_scan_tuples`, default 20 000, which bounds the resumed scan: a user
whose rows sit behind more than that many of other users' is short-changed again.
This corpus is nowhere near that, and raising it is a one-line change when it is.

The second is ordering: `ORDER BY distance` alone is non-deterministic, so both
adapters break ties on the embedding id.

Query adapters obey ADR-0001 Rule 1 (queries never decide): they select, join,
filter, order — no business rules in SQL.

### Feature gate — one flag, one pattern

`embeddings_enabled = EMBEDDING_PROVIDER is not None` in `feature_flags.py`
(mirroring `ai_enabled`), plus a `require_embeddings_enabled` **decorator**
mirroring `require_ai_enabled`. **No separate exposure/visibility flag:** partial
coverage is acceptable — an un-embedded unit simply does not appear in results.

Matching the existing decorator requires the embedding client to be built
**lazily**, and that is the whole reason `LazyEmbeddingClient` exists. A
decorator's body runs *after* FastAPI has resolved the endpoint's parameter
dependencies, so if the DI container builds a client that raises on missing
configuration, a disabled feature answers 500 before the gate ever runs. The AI
code has exactly the same raising behaviour — `_get_model()` raises when no
provider matches — and avoids the problem purely by constructing inside the
handler, which is what `get_ai_model`'s cache docstring describes. So the
container registers a client that defers `build_embedding_client` until the first
`embed()`. The worker keeps building eagerly: it only runs when a job exists, and
there a loud failure at construction is what you want.

The gate answers **403**. `require_ai_enabled` answers 410 Gone, which means
"existed here, permanently removed" rather than "not configured on this server";
aligning the AI endpoints is a small follow-up, not a reason to propagate it.

### Contracts

- `domain-module-independence`: **unchanged** — there is no `domain/semantic/`.
- `queries-are-dead-ends`: the search result views are read DTOs; the
  wildcard-covered contract already forbids `domain` and `*.commands` from
  importing `*.queries`, so `semantic` is covered without edits.
- `orm-boundary`: unchanged — `infrastructure.semantic.content` is not among the
  contract's `source_modules`, which is what permits its cross-module ORM reads.

## Deferred

Sequenced deliberately, so each lands as its own reviewable change. Live
enqueue-on-write and explicit soft-delete cleanup have since landed; what
remains:

- **One active backfill per user**, guarded by a unique index and recoverable
  through the existing batch cancel (issue #531).
- **Frontend.** A global search page across every content type and book, and
  surfacing related content in the UI. (Search within a book's Structure and
  Notes tabs has landed.)
- **Production wiring.** OpenRouter `baai/bge-m3`, confirming pgvector on
  Railway — **0.8 or newer**, since the read path sets `hnsw.iterative_scan` —
  and running the migration there.

## Alternatives considered

- **A `vector` column on each source table.** Rejected: cross-content ranking
  would need UNION-ing three indexes and could never rank a note against a
  highlight on one axis — the core use case.
- **A `domain/semantic/` module with an `Embedding` aggregate.** Rejected: no
  invariants or lifecycle to protect; it would be a module wrapping an enum and
  a value object, and would grow the independence contract for nothing.
- **Provider-branching client like `ai_model.py`.** Unnecessary: Ollama and
  OpenRouter both expose OpenAI-compatible `/embeddings`, so provider is just a
  base-URL.
- **Different models per environment** (e.g. local `bge-m3`, prod
  `text-embedding-3-large`). Rejected: mismatched dimensions would need two
  column definitions / migrations. Same model both sides = one 1024-dim column.
- **Embedding synchronously inside the write request.** Rejected: adds an
  external call and a failure mode to note/digest saves; the batch pipeline
  already models retries and progress.
- **Emitting domain events on save, handled into jobs.** Rejected for now: no
  event bus exists; source commands will enqueue explicitly, matching the digest
  flow. If a bus is later added, the `enqueue_for` calls move to handlers.
- **Joining source tables into the ranking query** to filter deleted content.
  Rejected: it puts three modules' knowledge into the adapter to buy something
  hydration already guarantees for free.

## Explicitly NOT adopted

- **Chunking / document-splitting of notes, highlights and digests.** Units are
  short in practice (notes, highlights, digest summaries) — one vector per unit.
  The text of Books is cut into Chunks, in tables of its own (ADR-0006). "In practice" is not a
  guarantee, though: `notes.body` is an unbounded `Text` column with no length
  validation on the way in, so `ContentSource` truncates at a character budget
  (`MAX_EMBEDDABLE_CHARS`) rather than trusting the assumption. Both the
  reconciliation scan and `get_embeddable_many` truncate through the same
  helpers, because they hash independently and a unit whose two hashes disagree
  is stale on every pass. The tail of an over-long unit is not indexed; indexing
  it is what chunking would buy, and that is the thing not being adopted here.
- **A visibility feature flag / coverage gating.** Partial coverage is fine.
- **Hybrid lexical+semantic ranking.** The existing highlight FTS
  (`plainto_tsquery`) stays as-is and complementary; fusing the two is possible
  later but out of scope.
- **Reading-session `ai_summary` as an embeddable unit.** Deferred; it is
  request-time, written once. Adding it later is one more `ContentType`.
- **Re-embedding on model swaps to a different dimension.** That is a column
  migration + full backfill by construction; same-dimension swaps are a
  `model_version` bump + reconciliation.

## Consequences

**Good**

- One index, one HNSW scan answers cross-content, cross-book, cross-language
  retrieval — the feature that motivates the work.
- The idempotency spine collapses backfill, toggling, and model drift into a
  single "missing or stale" rule, defined in one place.
- Reuses the `JobBatch` pipeline wholesale — progress tracking is free.
- Hexagonal boundaries hold with no new domain module, no contract changes, and
  no edit to any existing module.

**Costs**

- A derived projection maintained outside the write transaction — the exception
  to ADR-0001's "no projections". It drifts between a content change and the next
  backfill; the read path is what keeps that invisible.
- Until live enqueue lands, new content is not searchable until a backfill runs.
  That is the price of shipping the slice on its own, and it is recoverable at
  any time by pressing the button.
- Cross-module ORM reads in `content_source` — accepted coupling, concentrated
  in one file.
- Result hydration costs up to three extra queries per page (one per content
  type present). Revisit with a denormalised excerpt column if result sets grow
  far beyond launch `k`.
- pgvector is new operational surface (extension, HNSW build/maintenance), and
  the parts that only exist on Postgres — the vector operators, HNSW, `ef_search`
  — cannot be covered by the SQLite test suite.

## Open questions

- Denormalise a `content_excerpt` onto `embeddings` for zero-join result
  rendering, accepting display-only staleness? (Deferred; batched hydration is
  cheap enough at launch `k`.)
- Backfill scope granularity: whole-library vs per-book `POST` — start per-book
  to bound batch size?
- Filtered HNSW recall under `WHERE user_id` is handled by 0.8's iterative scan,
  but only as far as `hnsw.max_scan_tuples` (20 000) reaches. Raise it, or
  partition the index by user, if a single user's rows ever sit behind that many
  of another's?

## Amendment 2026-08-07 — grouped, per-type search

`GET /semantic/search` now runs **one nearest-neighbour scan per
`ContentType`**, with `limit` applying per type rather than to one combined
page. The original single-scan design let one type crowd out the others: a
book with thousands of highlights could fill the whole ranked page before a
single note or digest was ever considered. Three scans instead of one is the
direct fix, at the cost of three round trips instead of one — acceptable at
launch `k`, and `/related` (whose ranking still spans every type on one axis)
is unaffected.

Search results are now hydrated through
`application/semantic/queries/content_search.py`, not `hydration.hydrate_hits`.
`hydrate_hits` resolves the *embedding input* — text truncated at
`MAX_EMBEDDABLE_CHARS` and lossily concatenated for notes — which was never a
display field to begin with; a note's `text` could not be split back into a
title and a body. `hydrate_hits` still serves `/related`, which has no list UI
of its own yet to demand better fields.

The note scan now scopes to a book through `note_books` rather than
`embeddings.book_id`. This reverses the Read side's original decision to keep
the ranking query clear of other modules' tables. That cost is bounded now
that the note scan is its own statement rather than a branch inside a combined
one, and the original choice had a real cost of its own: `embeddings.book_id`
is NULL for any note linked to zero or several books (see *Storage* and
`content_source.py::_notes`), so such a note was unfindable by `?book_id=`
regardless of how exact its index copy was. The coupling is read-only, which is
what makes it tolerable — but it is not compile-time checked, so a shape
change to `note_books` in the notes module breaks the search adapter silently
rather than at review time.

ADR-0002's consistency model rule 2 — deleted content never surfaces — is now
enforced in two places instead of one: `hydrate_hits` for `/related`, and
`SearchHydrationQuery` for `/search`. Each hydrates through its own queries and
each drops a hit whose source row does not resolve, so the guarantee holds
independently on both paths rather than through one shared implementation.

Per-type scanning also changes the recall picture the Read side already
documents for `hnsw.max_scan_tuples`. The HNSW index is global over
`embedding`; `content_type` is a `String(20)` with no index of its own,
filtered only after the index scan returns candidates. A per-type scan for a
minority type therefore has to walk past every other type's tuples before it
accumulates `k` of its own, and the same 20 000-tuple bound that governs
filtered `user_id` recall governs this: the guarantee holds while roughly
`k × N_total / N_type` stays under it. At the default `k=10`, a type at 5% of
a user's embeddings costs about 200 tuples — nowhere near the bound. At the new
per-type maximum, `k=100` (double the old ceiling),
a rare type at 0.1% of a large corpus costs about 100 000 tuples, past the
bound, and that group comes back short or empty. Correctness is unaffected —
hydration still drops anything unresolved — but this is the same failure the
amendment exists to prevent, digests losing to a crowded type, relocated from
the ranking step into the index scan itself. The mitigation is the same shape
as the content key indexes already in `Embedding.__table_args__`
(`infrastructure/semantic/orm/embedding_model.py`): a partial HNSW index per
content type, so each type's scan never has to cross another's tuples to fill
its page.

## Amendment 2026-09-03 — score floors and a gated per-book cap

Both ranked reads now discard weak matches instead of showing them. A
nearest-neighbour scan always answers with its top `k`, so until now a query
with no real match came back with the least-bad rows and looked as confident as
one with a good answer. `/search` holds a cosine floor of **0.45**, `/related`
one of **0.60**, and a group that clears neither comes back empty. `/related`
additionally caps a page at **two results per book** per content type, but only
when at least **ten** pooled candidates scoring **0.62** or better come from
outside the book of the subject, the unit the page is ranked against.

The numbers come from the semantic-lab research repo (experiments 003 to 006):
the owner's library, two judges' relevance labels, and frozen evalsets. They are
recorded next to the constants they justify in
`application/semantic/queries/ranking.py`, which is the file to read before
changing any of them. Three things are worth repeating here:

- **The floors sit on plateaus, not edges.** No search floor between 0.35 and
  0.55 changes precision — the best nonsense query scores 0.435 and the worst
  real query's top hit 0.529 — so 0.45 is a wide target, not a tuned one.
- **The cap had to be gated.** Applied unconditionally it drops related
  precision@10 from 0.73 to 0.29 on the seven subjects whose only genuine
  neighbours are in their own book: a technical book or a novel. Gated, it
  leaves those at baseline and lifts distinct books per page from 2.5 to 4.0
  everywhere else.
- **They are tuned to one model and one corpus.** `bge-m3`, one library.
  Swapping the embedding model invalidates all four numbers, and the honest
  response is to re-run the lab rather than nudge a constant.

The rules are pure functions over the scan's hits, above the adapter, so the
pgvector and SQLite paths choose the same page from the same candidates.
`/related` over-fetches four times its `limit` per type to give the cap room to
reach past a book that has already filled its share — which also bounds what
the gate can see, since it counts within that pool.

This is also what settled the shape of the related UI. The 0.60 floor is
harmless on a merged page but guts a per-type note list — it drops 85 of 146
judged-relevant notes and empties 16 of 40 lists — so the frontend renders one
merged ranking rather than a strip per content type. Scores are one scale across
all three types, which is what makes the merge meaningful; the alternative,
giving notes a lower floor of their own, would have needed a measurement nobody
had and would have left three lists asking the reader to compare scores the
ranking had already compared.

## Amendment 2026-09-04 — the search read is no longer a semantic one

`GET /semantic/search` is now `GET /search`, under its own OpenAPI tag and its
own router module. Books whose title or author contains the query ride on top of
the ranked groups, matched by name rather than by meaning, so the read as a
whole stopped being semantic when that group was added — and it is the app bar's
search box, where finding a book by typing its title is the thing a reader
expects most.

`/semantic/related` and `/semantic/backfill` keep their path: they are still
purely about the embeddings index, and the `semantic` module keeps its name for
the same reason.

The response types are renamed around what is actually ranked.
`RankedContentGroups` (`RankedContentGroupsView` in the application layer) is
the three scored groups: the whole of what `/related` answers, and what
`GlobalSearchResults` extends with its unranked `books`. Previously the global
result subclassed a type named after the other route, which put the naming
exactly backwards.

Two things this deliberately did **not** change:

- **The embeddings gate.** `/search` still answers 403 when no embedding
  provider is configured, so a server without one has no book-name search
  either, even though that half needs no vectors. Degrading to the books group
  instead is a behaviour change, not a rename, and belongs in its own decision
  — taken in the amendment below.
- **The frontend's shared hook.** It is `useContentSearch`, not
  `useGlobalSearch`: the Notes and Structure pages call the same endpoint with a
  `book_id`, and under that scope no books are matched, which makes it a purely
  semantic read of one book's content. Only the generated client carries the
  endpoint's own name.

## Amendment 2026-09-04 — `/search` degrades to books instead of refusing

`GET /search` is no longer gated on the embeddings feature. Without an embedding
provider it answers 200 with the books matched by title and author and three
empty ranked groups, so the app bar's search box is offered on every server and
a reader can always find a book by typing its name. `/semantic/related` and
`/semantic/backfill` keep the 403 gate: they have no half that works without
vectors.

The branch lives in `GlobalSearchUseCase`, not in the router. Deciding what a
read answers is the use case's job, and only it knows that the book matches come
from a different query than the ranked groups; the router would have had to
assemble a second response shape to make the same call. The use case reads
`is_embeddings_enabled()` from `src.feature_flags` directly, as
`RegisterUserUseCase` reads `is_user_registrations_enabled()` — the application
layer is deliberately allowed that, and injecting the flag through the container
would buy testability the flag patch already provides.

The response schema is unchanged: a caller distinguishes the two modes by the
groups being empty, or by reading `feature_flags.embeddings` from `/settings`,
which the frontend already does. Nothing new in the body says "embeddings are
off", because nothing needs to — an empty group means "nothing to say about this
query" in both modes.

`MAX_BOOK_MATCHES` stays 5 whether or not the ranked half ran. One cap in both
modes; typing more of the title is what narrows an over-long list.

On the frontend the gate moves from `ContentSearchField` out to its callers.
`GlobalSearch` renders unconditionally and passes `requiresEmbeddings: false` to
`useContentSearch`; the Notes and Structure fields wrap themselves in
`EmbeddingFeature` and keep the hook's default. That default is what stops a
book tab filtering on a query the reader cannot see: those tabs keep `search` in
the URL, so a shared `?search=` link would otherwise empty a list whose input
the flag has hidden.

The MCP `search_library` tool drops its 403 branch; `find_related` keeps one.

## Amendment 2026-12-06 — one place to register a task

The background worker runs only inside the app process, and the standalone
entrypoint with its `worker_settings` is removed. `generate_content_embeddings`
builds its use case inline and is registered once, in the `functions` list of
`create_embedded_worker()` in `worker.py`. This replaces the ingestion section's
`_build_embedding_handler(db)` and its two worker-settings function lists.

## Amendment 2026-12-07 — the typed keys are the only key

`content_type` and `content_id` are gone from `embeddings`, with
`uq_embeddings_content` and the `CHECK` that held them equal to the content keys.
The content keys of the *Storage* section, `note_id`, `highlight_id`
and `digest_id`, are now the row's only key: which one is set says what the row
embeds. `ck_embeddings_one_content_key` requires exactly one, and each key's
partial index (`WHERE <key> IS NOT NULL`) is unique, so a unit holds at most one
embedding. Deletes cascade from notes, highlights and chapter digests as before.

`content_type` is not kept as a generated or checked column, because no query
needs it stored. Every read and write that knows its type filters on that
type's key column (`CONTENT_KEYS` in `infrastructure/semantic/orm/embedding_model.py`):
the repository's upsert, state lookup and `delete_for`, the reconciliation
join, the orphan sweep, the subject lookup of `/related`, and the per-type scans
of `/search`. The nearest-neighbour scans, the cross-type one behind `/related`
included, derive each hit's type and id in their `SELECT` from which key is set.
The HNSW scan never filtered through the `(content_type, content_id)` index, so
filtering on `<key> IS NOT NULL` costs no more, and the per-type partial HNSW
index the 2026-08-07 amendment proposes can take the same predicate.

Above the table nothing changes: the application layer still names a unit by
`(ContentType, content_id)`, and the repository maps that pair to the key.
An upsert now runs one statement per content type in the slice, since
`ON CONFLICT` names one unique index. A job's slice is of one type, so it is
still one statement in practice.

Excluding the subject from a `/related` scan compares with `IS DISTINCT FROM`:
every row of another type holds NULL in the subject's key column, and `<>`
would drop them all.
