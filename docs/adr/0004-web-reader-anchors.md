# ADR-0004: Position anchors for the web reader

- **Status:** Accepted
- **Date:** 2026-09-07
- **Amended:** 2026-09-13 — *Amendment 6* reverses §4; 2026-09-15 — *Amendment 7*
  settles what that amendment left open; 2026-09-15 — *Amendment 8* narrows *Amendment 2*;
  2026-11-27 — *Amendment 9* measures Page Views in the frame; 2026-11-27 — *Amendment 10*
  revises three session rules of *Amendment 3*; 2026-11-30 — *Amendment 11* drops the
  requirement that a Page View fit its session; 2026-12-02 — *Amendment 12* makes the
  Character Offset the derived ordering coordinate; 2026-12-02 — *Amendment 13* drops
  the Locator source hashes; 2026-12-03 — *Amendment 14* moves the conversion to
  `crossbill-location`; 2026-12-05 — *Amendment 15* revises the session rules of
  *Amendments 3, 10 and 12*; 2026-12-05 — *Amendment 16* links a Reading Session
  to the highlights on its Page Views; 2026-12-05 — *Amendment 17* gives a Reading
  Session one required stopping place; 2026-12-06 — *Amendment 18* serves a
  highlight's stored Locator without a reason; 2026-12-07 — *Amendment 20* gives
  a highlight's missing Locator one meaning; 2026-12-11 — *Amendment 21* records
  both readers' sessions through one recorder, by each Page View's own time;
  2026-12-12 — *Amendment 22* derives Locators on read and stores none
- **Applies to:** `backend/`, `frontend/`, and the `crossbill-location` library
  (the `xpoint-cfi` library until *Amendment 14*)
- **Resolves:** #730 (M0.1, part of the web reader epic #729)
- **Ground truth verified:** 2026-09-06

## Context

The web reader epic (#729) wants three things: read a book in the browser via
Thorium Web / Readium, jump from a highlight to its place in the book, and
create highlights and reading progress in the browser that KOReader also sees.
The third makes this a decision rather than an integration task — two readers
have to agree on where a passage is.

Today there is only one answer to "where is this". Highlights are created by the
KOReader sync alone and carry an `XPointRange`
(`domain/common/value_objects/xpoint.py`); chapters carry `start_xpoint` /
`end_xpoint`; reading progress is the latest session's `end_position`, itself an
xpoint resolved to a `Position` through `PositionIndex`. The **KOReader
xpointer** is therefore not one of several position formats in the system — it
is the only one, and every reading feature already built stands on it.

> **Amended by *Amendment 12*.** Progress is now the latest session's end
> Character Offset as a share of the book's text. `Position` and `PositionIndex`
> are gone.

Readium does not speak it. What Readium speaks (verified 2026-09-06):

- **`@edrlab/thorium-web` 1.6.0** is an npm package with a React 19 peer,
  matching the frontend. It ships **no highlight UI**: `textSelected` is a no-op
  and nothing calls `applyDecorations`. Everything about highlights is ours to
  build.
- **`@readium/navigator`** resolves a locator by **CSS selector plus text
  quote** — `text.before` / `text.highlight` / `text.after`, Hypothesis-style
  anchoring — scoped to a resource `href`, and has **no CFI support**.

And the conversion already exists. The companion library **xpoint-cfi**
(separate repo, `~/Code/crossbill/xpoint-cfi`) parses an EPUB and converts
KOReader xpointers; it passes **763/763 corpus highlights across 13 books**,
including an independent JS resolver, so the hard part — agreeing with
KOReader's own idea of document order and character offsets — is done and
measured. Readium-locator output was the one thing missing when this was
written, and landed in #731 (M0.2).

So the question this ADR settles is not "which format" but **which format is
authoritative, and what is merely computed from it** — the answer decides what a
highlight row stores, what breaks when an EPUB is replaced, and whether the
browser or the e-reader wins when they disagree.

## Decision

**The KOReader xpointer stays the canonical stored position. Everything the web
reader needs is derived from it.**

### 1. Canonical: the xpointer

Highlight positions (`Highlight.xpoints`), reading-session boundaries, and
chapter boundaries continue to be stored as KOReader xpointers, unchanged. The
web reader adds no column to any of them and changes no sync contract.

The reason is round-trip fidelity, not sentiment. KOReader is the only client
that *writes* positions today and it writes xpointers; storing anything else
would mean converting on the ingest path, where a conversion failure loses the
user's highlight. Deriving means it loses a *view* of one still safely stored.

> **Amended by *Amendment 6*.** The xpointer is still canonical. "The web reader
> adds no column" is not: R4.2 (#839) adds a derived locator column beside it,
> on the same terms as `position`.

### 2. Derived: the Readium locator

A **Locator** is `href` + `cssSelector` + `text.before` / `text.highlight` /
`text.after` (plus a `progression` estimate within the resource). It is computed
for the web reader from the stored xpointer and the EPUB file. It is **never the
source of truth**, is never the thing another feature reads to answer "where is
this highlight", and a stored locator — if measurements ever force us to persist
one (see §4) — is a cache entry, not a record.

The reverse direction exists too: a selection made in the browser produces a
locator, which is converted **to an `XPointRange`** before anything is written.
The write path stores xpointers whichever reader the reader used.

> **Amended by *Amendment 6*.** A stored locator is now a derived column with a
> source hash rather than a cache entry. Everything else stands, the reverse
> direction included.

> **Amended by *Amendment 13*.** The source hash is dropped: a book's EPUB is
> never replaced, so a stored locator cannot be stale.

**Ground truth corrected, 2026-09-07 (M2.1/#740, M2.2/#741).** The note in
*Context* above — that everything about highlights is ours to build — is right
about **thorium-web** and wrong about the toolkit underneath it. The Readium TS
toolkit **does** ship a decoration layer: `EpubNavigator.applyDecorations` and
`registerDecorationObserver` are public API on the navigator, the
`@readium/decorator` module supplies the styles and the diffing, and it is
injected into every publication frame; `@edrlab/thorium-web` simply never calls
any of it. What is ours to build is therefore the *conversion* and the *UI
around a selection*, not the drawing — rendering a highlight is one call on a
navigator we own, under a group name we reserve (`crossbill-highlights`). This
narrows the drawing work in R4.5 (#831) rather than changing any decision
above.

### 3. CFI is export only

EPUB CFI is a **nice-to-have export format, never stored and never on a read
path**. The Readium TS toolkit cannot consume it, so it buys nothing in-app; its
only value is interchange with tools outside Crossbill; it is tracked as a
nice-to-have in #760 (M5.5) and nothing depends on it. If it is ever built, it
is generated on request from the canonical xpointer like any other derived
form.

### 4. Derivation is on demand, with a per-book cache

Anchors are converted **at request time**, from the EPUB, with the parsed
publication held in a per-book cache keyed by the book's EPUB file so that
converting a whole book's highlights parses once (#732). Nothing is persisted.

Persisting derived anchors is a **contingent** decision, not a rejected one.
M3.1 (#745) measures conversion time for the largest book in the prod clone; if
it exceeds roughly **200 ms per book**, a follow-up adds persistence and this
ADR gets an amendment. Persistence is deferred rather than adopted because a
persisted anchor is a second copy of a position that can silently disagree with
the first, and that cost is only worth paying against a measured number.

**Measured, 2026-09-08 — see *Amendment 5*.** The threshold was exceeded (561 ms
worst book), and persistence was still not adopted: the cost turned out to be a
quadratic selector generator in `xpoint-cfi` rather than anything this cache or
a persisted anchor addresses.

> **Reversed by *Amendment 6* (2026-09-13).** Locators are derived at ingest and
> stored in a column; no read path derives one. Read that amendment before
> acting on anything in this section.

### 5. Every derived anchor is verified

A conversion is not trusted because it returned. **The text the derived anchor
resolves to is compared against the stored highlight text**, and the conversion
reports a match confidence so **callers can reject weak matches** rather than
render a highlight in the wrong paragraph. `normalize_for_comparison` is the
comparison; `before` / `after` disambiguate a repeated phrase.

This is what makes the derived layer safe to be lossy. An EPUB replaced with a
differently-typeset edition corrupts nothing — the stored xpointer is untouched,
and anchors derived against the new file simply fail verification, a visible
per-highlight "cannot locate this" rather than a confident jump to the wrong
place.

### 6. Backend placement: a new `web_reader` module

**All web-reader-specific backend surface lives in a new `web_reader` module** —
its own `domain/web_reader/`, `application/web_reader/` and
`infrastructure/web_reader/`, covering the anchor-conversion port and its
`xpoint-cfi` adapter as well as the publication-serving and reader APIs.

This was **decided by the maintainer on 2026-09-07 and supersedes the
`application/reading/protocols/` placement written in the body of #732**, whose
wording is the older plan.

The rationale is scope. The web reader is a distinct capability with its own
ports and read models — serving publication resources, positions, locator
views — none of which any existing reading feature needs. Folding it into
`reading` would grow that module with a whole second capability, when what
`reading` is for is sessions, progress, and the highlights the sync brings in.
Keeping the two apart also keeps the dependency honest: `web_reader` derives
*from* the canonical positions `reading` and `library` own, and nothing in
`reading` depends on the web reader existing.

Mechanically, adding the module means **listing `src.domain.web_reader` in the
`domain-module-independence` contract** in `backend/pyproject.toml`, as
CLAUDE.md requires for every new domain module. The other contracts need no
edits: `queries-are-dead-ends` and `application-no-infra` are wildcard or
layer-scoped, and cover a new module for free.

One thing to note against precedent: ADR-0002 gave `semantic` no `domain/`
module at all, on the grounds that an embedding row has no invariants worth a
module. `web_reader` is deliberately getting the full set. **The signal this
section watches for has half fired**: with R1 (#792) and R3 (#823) built,
`domain/web_reader/` holds `exceptions.py` and nothing else. Revisit once epic
#827 is done, not before — collapsing to an application/infrastructure-only
slice later is a smaller change than splitting a module out of `reading` would
have been.

## Alternatives considered

- **Store the locator as the canonical position.** Rejected: it makes the
  canonical position depend on the EPUB file we happen to hold — a locator's
  `cssSelector` is meaningless against a different edition, whereas the xpointer
  is the string KOReader itself will send back. The only writer today is the
  KOReader sync, so this moves conversion onto the ingest path, where failure
  loses data rather than losing a view. (*Amendment 6* is where that premise
  expired: the browser became a writer too.)
- **Store both, canonically.** Rejected: two writable positions for one
  highlight is two sources of truth, with no rule for which wins when they
  drift. Still rejected after *Amendment 6*: a derived column with a source hash
  is not a second canonical position, and the rule for which wins is that the
  xpointer does.
- **Adopt CFI as the interchange format between the two readers.** Rejected on
  the ground truth: `@readium/navigator` has no CFI support, so CFI would be
  converted to a locator anyway — a second derived hop that buys nothing.
- **Persist derived anchors from the start.** Rejected for now; see §4.
  **Adopted 2026-09-13 — see *Amendment 6***, on grounds §4 did not weigh.
- **Put the anchor port in `application/reading/protocols/`** (as #732's body
  says). Superseded by §6.

## Explicitly NOT adopted

- **Storing anything on `highlights` for the web reader.** No `locator` column,
  no `cfi` column; a locator reaches a view through the highlight **view DTOs**
  behind a query flag — a read model, which ADR-0001 already sanctions.
  **Reversed by *Amendment 6*:** R4.2 (#839) adds a locator column and its
  source hash to `highlights` and `reading_sessions`. No `cfi` column, still.
- **A migration of existing positions.** Nothing is rewritten; 763/763 corpus
  highlights convert as they stand, and *Amendment 6*'s new columns are
  backfilled from xpointers it does not touch.
- **Trusting a conversion without verification**, even for the reverse
  direction. A browser selection converting to an xpointer whose text does not
  match what the reader selected is a failed write, not a stored guess.
  *Amendment 6* reopened what that should cost the reader, not the verification;
  *Amendment 7* closes it, leaving this rule as written.
- **Changing the KOReader sync contract.** The plugin-only surface stays as it
  is, so no `koreader-plugin` minimum bump comes out of this ADR.

## Pending

Nothing. The one question *Amendment 6* opened — whether a reverse conversion
that fails verification should stay a rejected write — is settled by
*Amendment 7*: it should, and M4.2 (#751) implements it as a 422. The
whitespace question *Amendment 8* opened is settled in that amendment.

## Consequences

**Good**

- One canonical position format, unchanged, across both readers. A highlight
  made in the browser is the same kind of thing as one made on the e-reader, and
  the sync needs no new case.
- Every existing reading feature — progress, statistics, chapter attribution,
  the highlight views — keeps working with no migration, because none of them
  learns about locators.
- The derived layer cannot corrupt the canonical one. A bug in locator
  generation is a bad render or a bad column; the stored xpointer it was
  computed from is untouched, so the fix is a deploy and a backfill rather than
  a data-recovery exercise. (*Revised under Amendment 6*: there is now a
  backfill to redo, where before there was nothing.)
- Verification turns the hardest failure mode — an EPUB file replaced with a
  different edition — into a visible per-highlight failure instead of a silent
  wrong jump.
- `web_reader` keeps an entire capability's ports, read models and APIs out of
  `reading`, and the dependency runs one way only.

**Costs**

*Revised 2026-09-13 under Amendment 6. The two costs this list opened with —
EPUB parsing inside a user request, and invalidating a parsed-publication cache
on replace — are gone with the design that incurred them.*

- **Conversion cost moves onto ingest.** Sync and EPUB upload now pay it, for
  every row of a book rather than the rows a view renders. That is the right
  place — those paths are already slow and already parse the EPUB — but it is a
  real cost on a path a user waits on, and `Crossbill-App/xpoint-cfi#3` still
  decides how large.
- **A stored locator can be stale**, and something has to say so:
  `locator_source_hash` per row, checked on every read, plus a backfill on EPUB
  upload — one more invariant, in exchange for the cache invalidation it
  replaces. (*Removed by Amendment 13*: a book's EPUB is never replaced, so the
  hash and its check are dropped. This and the next two points read without
  "stale" and without the source hash.)
- **A row can be unplaceable, and callers must render that.** A null or stale
  locator is answered as "cannot place this" rather than recomputed, so every
  read path drawing one needs the empty case.

  > **Amended by *Amendment 20*.** A highlight row with a null locator is one
  > whose range has no single Locator, not one the book cannot place. Callers
  > still render the empty case.
- **Two representations to reason about.** A reader-facing bug now has one more
  question in it: is the stored xpointer wrong, or the locator derived from it?
  Verification and the source hash are what keep that question answerable.
- **A backend dependency on a git-pinned companion library.** `xpoint-cfi` is
  pinned to a tag (#732); a fix there is a two-repo change.
- **A new module to keep honest.** `web_reader` adds a name to the
  `domain-module-independence` contract and a module set that must not start
  reaching into `reading`'s internals as the epic grows.

**Open, tracked elsewhere**

- ~~**#731 (M0.2)** — `xpoint-cfi` has no locator output yet.~~ Landed.
- ~~**#745 (M3.1)** — the measurement that decides §4.~~ Made; see
  *Amendment 5*. It left open **Crossbill-App/xpoint-cfi#3**, the quadratic
  selector generation it found. *Amendment 6* moves that cost off the read path
  without removing it: it is paid at sync and at EPUB upload, where R4.2 (#839)
  meets it.

## Amendment 1: authentication for iframe resource loads

- **Date:** 2026-09-07
- **Resolves:** #737 (M1.4), the first of the two decisions left *Pending* above
- **Rebuilt by R1:** #800 (the token and the session route), #801 (cookie-only
  auth on the manifest, positions and resources)

Some second credential beside the SPA's access token is unavoidable, because the
access token is held in memory precisely so that nothing else can reach it. The
decision is which.

### What actually cannot carry a header

*Corrected 2026-09-13, against what R1 built.* This amendment originally argued
from "an iframe load is a plain browser request: it carries cookies and nothing
else" — the right conclusion from the wrong mechanism, and the mechanism decides
which routes need the cookie.

Readium never loads a chapter over the network into a frame. It reads the
resource as *text* through a fetcher the app supplies and builds a same-origin
`blob:` document from it (`ReadiumReader.publicationFrom`; see also *Amendment
2*, which turns on the same fact), so the manifest, the position list and every
chapter arrive through the app's own `fetch` — which could carry an
`Authorization` header if we wanted it to. What cannot is everything the *framed
document* then asks for on its own: images, stylesheets and fonts, resolved by
the browser against the `<base href>` Readium injects, with no JavaScript of
ours in the path. In an illustrated or webfonted book those are most of the
requests.

R1 therefore made **every** publication route cookie-only rather than mixing
credentials by route: `get_publication_reader`
(`infrastructure/web_reader/dependencies.py`) takes the cookie alone on the
manifest, the position list and the resources, and the Bearer token is spent
exactly once, on `POST .../session`, to mint it. One credential per route, and
it is the one a chapter's own images are able to present.

### A short-lived publication cookie, scoped to one book

`POST /api/v1/readium/books/{book_id}/session` is **Bearer-authenticated**,
checks that the book is the caller's (404 if it is not, as everywhere else in
the library), and sets an httpOnly cookie carrying a signed token that binds
**one user, one book, and an expiry**. It answers 200 with `{"expires_in": …}`
rather than 204: the cookie is httpOnly, so the page cannot read when it dies,
and it has to know in order to re-post before it does.

- **Signing** is a JWT, HS256, under `PUBLICATION_TOKEN_SECRET_KEY` falling back
  to `SECRET_KEY`, with a `type: "publication"` claim. Because that fallback key
  also signs access tokens, `verify_access_token` was tightened to require
  `type == "access"` rather than merely *not* `refresh`: a narrower credential
  must not be spendable as a wider one.
- **Scope** is the cookie's `path`, `/api/v1/readium/books/{book_id}/`, built
  from the *parsed* id. A browser sends it to that book's manifest, resources
  and position list, and offers it to no other book and to nothing else in the
  API. The server does not take the browser's word for it: the token's `book`
  claim is compared against the path's `book_id`, and a mismatch is **401** —
  the caller has presented no valid credential *for this book*, and 404 would
  mean telling a token scoped to book A whether book B exists.

  Non-canonical spellings of the same id — `/books/01`, `/books/%31`,
  `/books/+1`, all of which FastAPI parses alike — therefore get a cookie scoped
  to the canonical path, which a browser will not send back to the URL the
  reader used. An **accepted sharp edge**: canonicalising defensively would mean
  taking `book_id` as a string on every publication route, and the cookie can
  only come out narrower than the request, never broader, so the failure mode is
  401s rather than a cookie reaching a book it does not name, and nothing we
  ship builds one.
- **Flags** are the refresh cookie's, for the same reasons: `httpOnly`,
  `Secure` unless `COOKIE_SECURE` says otherwise (which is what lets a
  plain-http development server work).

  `SameSite` is **not** the refresh cookie's. *Corrected 2026-09-15 (#838),
  against what R1 shipped.* `Strict` was chosen on the reasoning that "the
  reader and the API are the same site", which is true of every request the app
  makes and false of the ones this cookie exists for. A chapter's own images,
  stylesheets and fonts are asked for by the `blob:` document Readium builds,
  and **WebKit counts that document cross-site**: under `Strict` — and under
  `Lax`, which is no better — Safari sends no cookie at all, so every image in
  every book 401s and the reader draws a broken image where the page should be.
  Chromium counts the same document same-site, which is why only Safari ever
  showed it and why Chromium-only tests could not.

  The cookie is therefore `SameSite=None`, falling back to `Lax` where
  `COOKIE_SECURE` is off, because `None` without `Secure` is a cookie the
  browser rejects outright rather than merely withholds. What `None` costs is
  bounded by what the cookie already is: every route it authenticates is a GET
  of one book's files, path-scoped and expiring with the access token that
  minted it, so a cross-site embed can spend it only for a response it cannot
  read for want of CORS. `PUT .../reading-position` is Bearer-only and stays
  that way.
- **TTL** is the publication token's own lifetime **as a ceiling, capped by what
  is left of the access token actually being spent** — the cookie's `exp` is the
  earlier of the two, and `Max-Age` and `expires_in` are that real number. The
  cap is the point: nothing revokes a publication token once signed, so a Bearer
  token with a minute left that bought a fresh quarter of an hour would be
  exactly the hole this TTL closes — a session that has ended (password changed,
  refresh family revoked) buying itself more reading on the way out. The route
  authenticates through `get_authenticated_caller`, which carries the access
  token's `exp` alongside the user; the reader re-posts on the schedule it
  already refreshes on (`useReaderSession`).
- **Every publication route takes it**, the manifest included, because they
  share one dependency. This widens nothing: a cookie is only ever issued to a
  caller that proved possession of a Bearer token for that same book, so it
  opens no door its holder could not already open — and one credential rule with
  one place to get wrong is the point of that dependency.

  **The read routes, and only those.** R4's non-publication routes take the
  Bearer token instead: the highlight-locator reads (#829) sit outside the
  prefix, and the reading-position routes (#830) keep it but decline the cookie
  dependency. Either way the cookie opens no write, which keeps the cookie
  read-only by construction: a credential a book's own markup can make the
  browser spend must not write.

It is deliberately **not a session**: nothing is stored, nothing is revoked, and
a token is a pure function of its claims. Its scope is what bounds it — one
book, read-only, for no longer than the token that bought it.

### Rejected: signed URLs

Signing each resource URL is equally stateless and needs no cookie at all. It
was rejected because the credential then travels **in the URL**: it lands in
access logs, proxy logs and browser history, and — since the navigator gets its
resource URLs from the manifest — it would have to be minted into **the manifest
itself**, which is a cached document. A cookie keeps the credential in a header
a log does not record, and lets the manifest stay one document for everyone.

### Not adopted

- **Widening the cookie to the whole API.** It authenticates reading one
  publication; anything else is what the Bearer token is for.
- **A revocation list for publication tokens.** At a TTL bounded by the access
  token's own, this adds a store and a lookup to buy back minutes.
- **Any change to the plugin surface.** The plugin does not load publications,
  so no `koreader-plugin` minimum bump comes out of this amendment either.

## Amendment 2: a publication's own scripts

- **Date:** 2026-09-07
- **Arises from:** #741 (M2.2), found in adversarial review of the reader route

*Amendment 1* settled how a publication resource authenticates. It did not ask
what the thing inside the frame may do, and the answer was "everything".

`@readium/navigator` frames each resource with
`sandbox="allow-same-origin allow-scripts"` (`FrameManager.ts`) and the framed
document is a `blob:` URL minted by the SPA, so the frame is **same-origin with
the app**; the CSP the library injects permits the content's own JavaScript
outright (`script-src ${domains} blob: 'unsafe-inline'`, `FrameBlobBuilder.ts`).
A `<script>` in an EPUB therefore ran with the reader's own privileges — not
theoretically: a test fixture's `onload` handler reached `parent.document.body`
and marked it.

That matters because **Crossbill's books are uploaded by their owner from
wherever they found them**: the library is not a trust boundary, and a
downloaded EPUB is closer to a downloaded web page than to a document.

**Decision: a publication's markup is disarmed before Readium ever frames it.**
The `Publication`'s fetcher is ours and Readium builds every frame from what it
returns, so a wrapper around it
(`frontend/src/components/reader/sanitizeResponse.ts`) parses each HTML/XHTML
resource, removes `<script>` elements, `on*` handlers, `javascript:` URLs and
`<meta http-equiv="refresh">`, and prepends
`script-src blob:; object-src 'none'; child-src 'none'`. CSP policies combine by
intersection, so ours meets the library's at `blob:` — exactly the line between
Readium's own injected scripts, which arrive as `<script src="blob:...">`
(`Injector.ts`), and the book's, which never do.

**Rejected: dropping `allow-scripts`.** Readium injects `css-selector-generator`
into every document (`epubInjectables.ts`), and that is what turns a browser
selection into a Locator — §2's write path, and the ground epic #827 stands on.

**Rejected: dropping `allow-same-origin`.** An opaque-origin frame cannot be
scripted by its parent at all, which is how the navigator drives it.

**Residual, accepted for now.** This is a mitigation, not a sandbox: the frame
is still same-origin, so anything that does get script running there has the
page. Scripted EPUB content does not work, which is the intended trade. The
architectural fix is a separate origin for publication resources; Readium's
blob-URL design makes that awkward and no ticket carries it.

**Residual closed at the source.** The part of that residual about *documents
loaded directly* rather than framed — a frame navigating itself, or any path
reaching a resource URL without the sanitising fetch — is handled by the server:
`GET /api/v1/readium/books/{book_id}/resources/{path}` answers with
`Content-Security-Policy: sandbox` on both 200 and 304, giving such a document
an opaque origin and no scripts whatever the frontend does. It costs the reader
nothing, because the navigator reads the response as *text* and frames a blob it
builds itself. `SecurityHeadersMiddleware` was changed in the same place to
leave a response's own policy alone rather than overwrite it.

## Amendment 3: how web reading becomes reading sessions

- **Date:** 2026-09-07
- **Resolves:** #742 (M2.3), the second of the two decisions left *Pending*
  above
- **Built by:** R4.4 (#830) and R4.7 (#833). None of it is on `main` yet; both
  tickets carry this amendment as the plan of record.

Reading progress is the `end_position` of the latest row in `reading_sessions`,
and the statistics page is `ReadingStatisticsCalculator` over every row of it.
Neither knows the web reader exists, so this amendment settles what the browser
has to write for those two to keep being right.

> **Amended by *Amendment 12*.** Read `end_position` in this amendment as the
> session's end Character Offset, which follows the stored xpoint range rather
> than the reader, and the jump back as measured in Character Offsets. The
> resolved `Position` on `web_reading_positions` and the backfill of the book's
> own `end_position` are gone.

### The reader writes real reading sessions

**Web reading produces ordinary `reading_sessions` rows** — the same table, the
same columns, the same meaning — rather than a parallel notion of progress the
progress bar and the calculator would have to learn about. Nothing in `reading`
changes, and a session made in the browser shows up in the statistics, the
activity grid and the book-details view because it is not a special kind of
row.

A session is written by the position endpoint itself, on the request that
reports a position:

- **It starts on the first position write after the book is opened**, not on
  opening. The navigator announces where it is as soon as a frame loads, so
  "opened" is a moment the browser reports whether or not anybody reads
  anything. The frontend remembers the position the book opened at and writes
  only once it *changes*, so opening a book and closing it again records
  nothing.
- **It grows on every write after that.** `end_time` becomes the moment
  reported and `end_position` where the reader now is, while the xpoint range
  is extended to the furthest the session reached (`ReadingSession.extend_to`).
  A reader paging backwards moves `end_position` back with them; the range keeps
  its furthest extent, because a range that ran backwards would not be one.
- **It is kept alive while the reader is on one page.** Sitting still is not
  having stopped, so the reader re-sends its position every ten minutes while
  the tab is visible — a third of the idle window below — and an unchanged
  position is still a position arriving. A hidden tab sends nothing, which keeps
  a book left open overnight from recording a night's reading.
- **It ends by not being extended.** **Nothing has to run to close a web
  reading session.** Its `end_time` is already the last position it was told
  about, so a session that stops being extended is over the moment it stops.
- **A gap decides where one sitting is cut from the next.** A write arriving
  more than `WEB_READING_SESSION_IDLE_SECONDS` (default 30 minutes) after the
  open session's end starts a new session. Generous on purpose: over-counting is
  structurally impossible, so the timeout decides only *granularity*.
- **Leaving the book closes it explicitly.** The frontend's last write carries
  `closing`, which clears the pointer to the open session so the next sitting
  starts fresh however soon the reader comes back. Written with a `keepalive`
  fetch, the only kind of request a page may leave behind.

> **Amended by *Amendment 10*.** A session now starts on an `opening` write,
> sent as the book comes up, and the `closing` write deletes one that fails the
> KOReader sync's filters. The reader also sends `closing` on `pagehide`, since
> closing the tab or reloading unmounts nothing.

> **Amended by *Amendment 15*.** A write moves where the session stopped to the
> place written, backwards as well as forwards; nothing keeps the furthest extent.

> **Amended by *Amendment 19*.** Nothing keeps a session alive while the reader
> is on one page: the heartbeat is gone, and a Web Reader Page View on screen
> longer than the idle gap is dropped.

> **Amended by *Amendment 21*.** A session is made from the Page Views the
> writes carry, by each one's own time: it begins with the first, grows with
> each shown within the idle gap after its end, and stops where the last one
> shown starts. There is no `opening` or `closing` write, no open-session
> pointer, and `ReadingSession.extend_to` is gone.

The session records `device_id = "crossbill-web-reader"`, a name three places
share (`domain/common/devices.py`, since §6 keeps `reading` from depending on
the web reader existing). It keeps browser reading distinguishable in the
sessions list, and its content hash from colliding with a KOReader session.

**A session's pages are Readium position numbers.** `start_page` / `end_page`
have never been a canonical pagination — a KOReader session carries *that
device's* page numbers, which depend on its screen and its font — so the honest
equivalent for a browser session is this API's position list, which the reader's
chrome counts "Page X of N" from. The number arrives as `locations.position`,
and a value outside Readium's 1-based list is treated as absent, not refused.
The range keeps the furthest the sitting reached, as the xpoint range does.

Leaving them null was not merely a blank line on a card: the activity grid
counted pages only when **every** session of a book had them, so one page-less
web session silently rewrote a KOReader-read book's whole year from pages into
minutes.

> **Amended by *Amendment 15*.** A Web Reader session stores no pages, and the
> request carries no `locations.position`.

**A jump back across the book is a new sitting.** Somebody who finishes a novel
and starts it again half an hour later would otherwise be one sitting reporting
three hundred pages with a progress bar on page one. So a backward jump of more
than **a quarter of the book** ends the sitting: a quarter is navigation, not a
sequence of page turns, and re-reading the previous chapter sits inside it.

> **Amended by *Amendment 10*.** The sitting the jump ends is extended to the
> jump's moment, though not to where it landed.

> **Amended by *Amendment 15*.** A jump back no longer ends a sitting.

### The new table is a bookmark, not a second source of truth

`web_reading_positions` (one row per reader and book) holds the Readium locator,
the xpointer it converted to, the resolved `Position`, when it was recorded, and
the id of the session still being extended. **It is not where "how far through
am I" is answered** — that stays the latest session's `end_position`. It holds
the two things a session cannot: the locator, so a browser can be put back
precisely where it was (*Amendment 4*), and the open-session pointer.

> **Amended by *Amendment 6*.** The row carries a `locator_source_hash` as well,
> so the browser's own stored locator can be told it is stale after an EPUB
> replace. See *Null is a real answer*.

> **Amended by *Amendment 21*.** The open-session pointer is gone (migration
> 116). The row holds the locator and where it converted to, nothing else.

### Endpoints, and where they live

`GET` and `PUT /api/v1/readium/books/{book_id}/reading-position`, under the
`readium` prefix rather than `/books/{id}/` as #742's body wrote it. The prefix
is now inherited rather than argued: #830 may keep it or move the routes out.

> **Amended by R1 and R4.4 (#830).** Both routes are **Bearer-only**, whatever
> prefix they keep: the publication cookie must not open a write, which is what
> makes it read-only by construction (*Amendment 1*). The departing write sets
> `Authorization` from `getAccessToken()` explicitly — a `keepalive` fetch can
> carry a header.

The `PUT` body is the locator as the navigator serializes it, plus `recorded_at`
and `closing`. An overtaken write is answered with what is stored rather than
refused: the debounced write and the one a closing tab sends race by design.

### A reading position usually has no quote at all

**Corrected 2026-09-07, from the maintainer's own reading.** The paragraph this
replaces assumed a reading position arrives with a text quote and a CSS
selector. It arrives with neither: `EpubNavigator` reports a page turn in a
reflowable book from its column snapper's `progress` event, and the Locator it
builds carries an `href`, a `position`, a `progression`, an empty `fragments`
array and no text whatever. Every real position write was therefore refused,
while every test passed, because the fixtures were shaped like a **selection**.

So the conversion synthesises a quote out of the document itself when the
Locator brought none, and hands it back through the same tested conversion the
quote path uses. `AnchorSource` records which of three it was: **`QUOTE`**, the
Locator's own text, what a selection produces; **`ELEMENT`**, the first run of
text in the element a `cssSelector` or fragment id names; **`PROGRESSION`**, the
text at that fraction of the resource — what a page turn produces, and therefore
the ordinary case rather than the exotic one.

### The confidence floor, one per kind of anchor

§5 requires callers to reject weak matches. The three anchors are not points on
one scale, so each is **capped** at what the Locator's own evidence was worth
and compared against its own floor, rather than all three against one:

| Anchor | Ceiling | Floor | Because |
| --- | --- | --- | --- |
| `QUOTE` | `BOTH_CONTEXTS` | `HIGHLIGHT_ONLY` | Graded on evidence the caller supplied — §5's case exactly |
| `ELEMENT` | `HIGHLIGHT_ONLY` | `HIGHLIGHT_ONLY` | Names one place, corroborated by nothing else |
| `PROGRESSION` | `FUZZY` | `FUZZY` | Approximate by construction, and accepted anyway |

`HIGHLIGHT_ONLY` for a quote refuses exactly the two grades that mean *we do not
know which place this is*: `FUZZY`, the quote not being in the book as written,
which is the shape a replaced edition takes, and `AMBIGUOUS`, the quote
occurring several times with neither context settling which. That is one grade
below what a *highlight* will demand (#831): a highlight in the wrong paragraph
is a lasting falsehood about what the reader marked, while a reading position
that is off costs a moment finding one's place.

**Accepting `PROGRESSION` is the load-bearing choice here**, and it is what the
live failure taught: a floor that refused an approximate anchor would refuse to
record reading at all, since almost every reading position *is* one. What still
refuses is the conversion failing outright — a Locator naming a resource the
book does not have — and a refusal is **422**, not 400: the request is well
formed and the caller could not have sent anything better.

Asking the frontend for a richer Locator was rejected: the snapper's `progress`
message has no text in it, and scraping the iframe's DOM on every page turn
makes the *client* do work the server already has the parsed book for.

### Concurrency, and the two clocks

Two tabs of the same book write independently. **The position is claimed first,
in one conditional upsert, and the session is written only by the request that
won the claim** — `INSERT … ON CONFLICT (user_id, book_id) DO UPDATE … WHERE
updated_at < :written_at`, with the open-session pointer attached under `WHERE
updated_at = :written_at` so only the latest writer may move it. (Residual: two
genuinely simultaneous *first* writes can each create a session between the two
statements, leaving one stray zero-second row.)

> **Amended by *Amendment 21*.** Every write's Page Views are recorded, whether
> or not it won the claim, in the same transaction as the claim. The claim's row
> lock orders two writes for one reader and book.

**`updated_at` is the server's clock**, and it decides *whether a write happens
at all*. Ordering on the reader's own clock reads well until a second device is
five minutes slow, at which point every write it will ever make is older than
what is stored and is refused for good — a permanent, silent failure to record
anything.

**`recorded_at` is the reader's clock**, and it decides *whether a write moves
the position*. Arrival cannot answer that: a tab idling on page 20 while another
reads on to page 100 sends its dying write **last**, carrying a page its reader
left an hour ago. So the upsert carries both conditions, and a write that does
not move the position still lands — it extends the sitting, and closes it if
that is what it came to say. This is also why a heartbeat carries the
observation's own moment rather than the moment it fires.

> **Amended by *Amendment 19*.** There is no heartbeat. A departing write still
> carries the observation's own moment.

**Neither clock measures reading.** A session's start and end are the server's
clock alone, so no client can be credited with time it did not spend — a
stronger guarantee than any bound on what a client may claim.

> **Amended by *Amendment 19*.** A session's reading time is the sum of its Page
> Views' durations, which the browser measures, each bounded to the idle gap. The
> server's clock still keeps the session's start and end.

### What a locator may claim, and what the book learns

Both numbers a locator carries are bounded at the schema, and again inside the
anchor port on its own account, since a port is reachable from more than one
caller. Both feed arithmetic. `locations.position` is an index the browser read
out of a position list *this API served it*, so its ceiling is
`MAX_PUBLICATION_POSITIONS`; an
unbounded one is a 500 or billions of pages credited. `locations.progression` is
multiplied by a resource's length and rounded, so `NaN` and `Infinity` — which
JSON has no literal for but Python's parser reads anyway — become 500s out of
`round()`; non-finite values are read as *no progression* rather than refused,
because a 422 body quoting `NaN` back cannot itself be serialised.

**The book's own `end_position` is backfilled on the way past.** Progress is a
fraction of it, and until now only the KOReader upload path ever measured a
book's length, so a book read only in the browser had no denominator.

### Not adopted

- **A background job to close idle sessions.** There is nothing to close; a
  sweeper would exist only to write an `end_time` that is already correct.
- **Ordering two writes by the reader's clock.** It trades a sub-second
  reordering for a device with a slow clock never recording anything again.
- **A `web_reading_progress` notion of its own**, read by the progress bar
  instead of sessions. A second answer to a question that already has one.
- **Writing a position on open.** It would start a session for opening a book,
  and — once a resume restores a stored position — write that position back.
  (*Adopted by Amendment 10*, which deletes such a session on close; dropped
  again by *Amendment 21*.)
- **Any change to the plugin surface.** No `koreader-plugin` minimum bump.

## Amendment 4: resuming from the latest position of any device

- **Date:** 2026-09-07
- **Resolves:** #743 (M2.4)
- **Built by:** R4.4 (#830), the read half, and R4.7 (#833), the reader

*Amendment 3* settled what the browser writes. This settles what it reads back,
a wider question than it looks: somebody who read three chapters on their
e-reader last night expects the book to open there, not where this browser was
last week.

### The later of two sightings wins

`GET /api/v1/readium/books/{id}/reading-position` answers **where the book
should open**, not what the browser last stored. Two candidates, weighed on
when the reader was at each:

1. **The stored web position**, at its `recorded_at`. It carries the locator
   verbatim.
2. **The end of the latest reading session another device wrote**, at its
   `end_time`.

Ties go to the stored web position, because it is the row the reader themselves
last moved.

> **Amended by *Amendment 6*.** Candidate 2's locator was derived from the
> session's xpointer on the way out. It is now a stored column (#839), read like
> candidate 1's; a session whose locator is null or stale is answered
> `unresolved` rather than re-derived. **This read runs no EPUB parse at all.**

### Sessions the web reader wrote are left out of (2), and that is the dedupe

A web write records a position and an ordinary `reading_sessions` row about the
same moment, so such a session never adds information — but it would frequently
*win*, because its `end_time` is the **server's** clock while the position's
`recorded_at` is the **reader's**. A reader whose clock runs a minute behind
would have their exact stored position thrown over for a session row about the
same page. Filtering on `device_id` is what stops it.

**The sync refuses that id** (422). A synced session wearing it would be taken
for the browser's and left out of the search for ever — a wrong answer rather
than a missing one. Crossbill minted the name for its own sessions, so refusing
it takes nothing from any client that exists and needs no plugin bump.

### A synced session must name an instant

The comparison above puts a device's clock against a browser's, so **session
moments must carry a UTC offset** and are normalised to UTC at the schema — a
rule `main` does not yet enforce (`reading_session_schemas.py:43-44` takes a
bare `datetime`), and R4.4 (#830) now carries it. The related rule — the sync
refusing `crossbill-web-reader` as a `device_id` — holds on `/reading_sessions/sync`
and on the origin device of `/highlights/sync`; no plugin release builds that id,
so it needs no `koreader-plugin` minimum bump. A naive value handed to a
`timestamptz` column is read in the connection's time zone, so the same request
denotes different instants on different deployments and would put a device in
Helsinki three hours into its own future.

This is deliberately **not** the rule the highlight path follows: KOReader's
annotations carry the device's own wall clock with no offset to parse. Sessions
are built from Unix epochs through `os.date("!%Y-%m-%dT%H:%M:%SZ")` and always
have been, so requiring here what the plugin has always sent breaks no released
version — again, no bump. `as_aware` stays what it was, a rule about **storage**
repairing the offset SQLite drops, sound only while no boundary lets a client's
naive timestamp reach a column.

### Verification, for this direction, is "it resolved"

§5 requires a derived anchor to be verified against the stored text. A *reading
position* has no stored text — unlike a highlight, that is the whole difference
between them — so there is nothing to compare a locator against. What the
response reports instead is `source` and `unresolved`: a position that cannot be
placed against the EPUB now held is the shape a replaced edition takes, and the
reader is told their place was lost rather than dropped at page one.

### Dwelling is reading; arriving is not

The browser opens the book *at* the restored place, through the navigator's
constructor, so there is no visible jump and no navigation to write down. The
position writer suppresses everything reported while the book is being built —
the place it opened at, the place the frame settled on once the columns were
laid out — because nobody has turned a page in a book not yet on screen.

The bracket is drawn around **time**, not around the restored locator: a hold
that asked "is this still the place we restored to" would swallow a reader
turning pages through a long chapter, since a position is a span of the resource
and not a rendered page. Once the book has arrived, every report is the
reader's.

The heartbeat is deliberately untouched, so a restore **alone** writes nothing
while a restore plus ten minutes of reading writes, because of the reading —
exactly as it does for somebody who opens a new book and reads its first page
for ten minutes. Closing the ten-minute granularity would mean writing on open,
which *Amendment 3* rejects, or a dwell threshold with no measurement behind
it.

> **Amended by *Amendment 19*.** There is no heartbeat. A restore writes the
> opening (*Amendment 10*), and a reader who stays on the restored page writes
> nothing more until they move or leave the book.

## Amendment 5: the §4 measurement, and what it decided

- **Date:** 2026-09-08
- **Resolves:** the measurement §4 scheduled, made in #745 (M3.1)

> **Superseded by *Amendment 6* (2026-09-13).** Persistence was adopted, on
> grounds this measurement did not weigh — not on a second measurement, and not
> because the number moved. The numbers and the diagnosis below stand;
> `Crossbill-App/xpoint-cfi#3` is still worth fixing. Read Amendment 6 before
> acting on this section's decision.

§4 said derivation stays on demand unless conversion costs more than roughly
**200 ms per book**, in which case a follow-up persists anchors and this ADR
gets an amendment. The measurement was made against the development clone: 15
books carrying xpointed highlights, 356 highlights between them, EPUBs from 0.08
to 8.5 MB. It came out **over the line**, and this is the amendment — but not
the one §4 anticipated, because the number is not where it was expected.

### The numbers

| | worst | typical |
| --- | --- | --- |
| Parse (`EpubMap.from_bytes`) | **1.0 ms** | ~0.5 ms |
| Convert every highlight of the book | **561 ms** (54 highlights) | 1–40 ms |
| Whole book, cold cache | **531 ms** | |

Second worst: 154 ms for 20 highlights. Everything else finished inside 45 ms.

### Parsing is not the cost, and the per-book cache buys nothing here

Converting the worst book a second time against the **already parsed**
publication took 533 ms against 531 ms cold. Cold and warm are the same number,
which settles two things at once.

The first is that §4's per-book cache — the thing this ADR built to make a whole
book cost one parse — **does not help the books that are slow**. It was not
wrong to build: it keeps a book's list from re-parsing the file per highlight,
and the measurement above is only one parse deep *because* of it. But the cost
it amortises turns out to be ~1 ms, and the cost that hurts is per *highlight*
and amortises against nothing.

The second is that **caching a parsed publication more widely is not worth
building**, which answers the review suggestion (#734) that the manifest path's
reparse be cached alongside the anchor cache. That parse costs at most
**2.9 ms** across the same corpus. A cache for it would buy single-digit
milliseconds and add a second thing that must be evicted correctly — the failure
mode this ADR calls out as noisy. Not adopted, on the measurement. (Unmeasured,
and the one thing that could change this: the numbers price a parse of bytes
already in hand, not an S3 fetch of them. If the manifest is ever slow in
production, the fetch is what to measure.)

### Where the time actually goes

A profile of the worst book puts **2.1 of its 2.2 seconds** inside
`xpoint_cfi.css_selector.resolve_selector` → `_matches_compound` → `_nth_child`
→ `element_children`: generating a CSS selector for a highlight involves proving
the selector unique, which rescans sibling lists, once per candidate. Books
built as a few flat, enormous spine documents pay about **10 ms per highlight**;
well-structured books pay about **0.2 ms**. The 561 ms is therefore not "large
book" — the 8.5 MB book in the corpus converts 44 highlights in 13 ms — it is
*flat* book.

### Decision: fix the generator, do not persist anchors

**Persistence is not adopted.** It would be building a second copy of every
position — the thing §4 warns is a second source of truth that can silently
disagree — to work around a quadratic loop in a library we own, in a repository
we can change. Filed as **Crossbill-App/xpoint-cfi#3**: build the sibling index
once per parent rather than rescanning per call.

**Persistence remains the fallback, not a closed door.** If the library fix
under-delivers — if a real book still costs more than ~200 ms after it — the
case §4 makes reopens on the same terms, with a second measurement behind it.

### What this ticket did instead, and it is not a substitute

**None of it is on `main`.** M3.1 was a measurement with a spike behind it, and
the spike was never merged. What follows is the reasoning as it stood; it is
recorded because the measurement rests on it, not because the code exists.

The spike derived locators only for the highlights a view would actually render,
so a search showing three matches of a heavily annotated book converted three
rather than all of it. Worth having whatever the library did, but it did not
answer the question above: a reader **drawing every decoration in a book** asks
for the whole list by construction, and on a flat book with a couple of hundred
highlights that was seconds. R4.5 (#831) was where that number would have been
met in earnest — until *Amendment 6* took the conversion off the read path
altogether, which is what makes that draw one `SELECT` instead.

One thing the measurement settled on the spot: derivation belongs off the event
loop (`asyncio.to_thread`), the parse included. Half a second of lxml inline on
the loop is half a second of every other request in the process, which the
per-book cache had been quietly hiding. That holds for the ingest paths
*Amendment 6* moves the conversion onto, which is where it now has to be done.

## Amendment 6: locators are derived at ingest and stored

- **Date:** 2026-09-13
- **Resolves:** #828 (R4.1, part of epic #827)
- **Reverses:** §4

§4 said a locator is computed at request time and nothing is persisted. **It is
now computed when a position arrives, and written to a column.**

> **Amended by *Amendment 22*.** No Locator is stored. The Web Reader derives each one from
> the xpoints when it reads it; only the browser's own reading position keeps one.

### §1 still holds, and that is why the reversal is small

The xpointer remains the canonical position for everything KOReader syncs. A
stored locator is a **derived column** beside it, carrying a
`locator_source_hash` naming the EPUB it came from. That gives it the standing
`highlights.position` and `reading_sessions.start_position` / `end_position`
already have. A derived column is not a second source of truth: where it
disagrees with the xpointer the xpointer is right, and the hash says so.

> **Amended by *Amendment 12*.** The derived columns that order and place a row
> are now its Character Offsets; the `position` columns are dropped.

> **Amended by *Amendment 13*.** A stored locator carries no source hash. Read
> every mention of `locator_source_hash` below, and in *Amendments 3* and *4*,
> as history.

### What broke §4

**The repo already does exactly this, for a sibling value.** Positions are
resolved from the xpointer at ingest and rewritten when the file changes:

| Where | What it does |
| --- | --- |
| `highlight_upload_use_case.py:167-172`, `:213-215` | Builds a `PositionIndex` from the EPUB on the sync path, resolves each incoming highlight against it |
| `reading_session_upload_use_case.py:120-125`, `:250-261` | The same for a session's two endpoints |
| `ebook_upload_use_case.py:204-234` (`_backfill_positions`) | Rewrites every existing highlight and session of the book when an EPUB arrives |

§4 argued from first principles and did not look at the precedent in the tree.
Against it, a locator derived on the fly was the odd value out rather than the
safe one, and the machinery a stored one needs already exists.

**Files do not change in practice, and there is a marker when one does.** The
cost §4 was avoiding is a stored value silently disagreeing with the file it
describes. `book_publications.content_hash` (R1,
`infrastructure/web_reader/orm/book_publication_model.py`) already names the
digest of the EPUB a derived row came from, and `locator_source_hash` says the
same per row: disagreement is detectable, not silent.

**§1's premise stopped being true — in the reverse direction.** §4 rests on §1's
argument that the xpointer must stay canonical because KOReader is the only
client that *writes* a position, so converting at ingest would put a conversion
failure on the path where it loses data, while deriving on read only loses a
view. The browser is already a position writer in R4.4 (#830), and once it makes
highlights (M4, #749 — a later milestone, not this epic), a locator is the
*input* for those rows and the xpointer is the derived side. That is what makes
an ingest conversion unavoidable in the **reverse** direction. It does not by
itself decide the **forward** one, which is what §4 was about: the bridge is
only that deriving forward on read, beside a reverse path that converts at
ingest, is inconsistent. Consistency is the lightest of the three legs, and on
its own it would not have outweighed the cost §4 named — it is the precedent and
the hash that carry the reversal.

**Amendment 5's case is unchanged; what it could not see is the writer.** It
measured 561 ms for the worst book, found the cost inside a quadratic selector
generator (`Crossbill-App/xpoint-cfi#3`, still open) and declined to persist
anchors to work around a bug in a library we own. That reasoning stands and this
amendment does not overturn it: the library fix is still worth making, and
persistence is no substitute for it. What changed is not the number — it is that
the browser became a writer, so a converting write path has to exist whatever
the generator costs. Storing what that path produces is not free: R4.2 (#839) is
a migration, three ingest wirings and a `LOCATOR_BACKFILL` job batch. What it is
not is a *new* mechanism — it is the conversion that write path already runs,
written down.

### What does not change: the reverse conversion still needs the EPUB

`book_publications.publication` is manifest-level only — reading order, hrefs,
media types, table of contents, metadata, no DOM whatever
(`application/web_reader/publications.py`) — so nothing stored can answer "which
text node does this selector name" without the EPUB bytes and an lxml parse. A
locator the browser writes is still fetch, parse, convert, verify, store both
(#830).

Only the **read** paths lose the EPUB dependency, and they lose it completely: a
view renders a highlight from its stored locator, and drawing every decoration
in a book (#831) is one `SELECT` rather than a whole-book conversion. §4's
parsed-publication LRU, its content-hash key and its eviction go with them.

### The design that replaces the cache: a batch, not a cache

The anchor port takes **EPUB bytes and a mapping of xpointers**, and converts
the mapping against one parse. Every caller is an ingest loop over a book's rows
and already holds the bytes, so there is no cross-request cache, no eviction
rule, no content-hash cache key and no fan-out for an upload to remember.

Amendment 5's own numbers are why a batch is enough where a cache was not.
Parsing is ~1 ms, and the worst book converted in 533 ms warm against 531 ms
cold: what the cache amortised was the cheap half, and a batch amortises the
same across the same rows. The expensive half is per highlight, amortises
against nothing, and leaves the read path by being stored rather than by being
cached.

**Measured again while building #828, and the batch is worth more than "~1 ms"
suggests.** `EpubMap.from_bytes` is lazy: it reads the container and the package
document in 0.3-1.0 ms and defers each spine document's lxml parse to
`book.doc(n)`, which the map then holds. So a batch amortises both the archive
open *and* every document parse its rows touch, where a per-row call would
repeat both. Across the 11 EPUBs in `backend/book-files/epubs`, 40 paragraphs of
one book convert 1.2x-6.5x faster batched than with a fresh map per row — worst
case 104 ms unbatched against 19 ms. The spread is the rows' own doing: 40 rows
spread evenly over a twenty-document book leave the batch parsing nearly a
document per row, while rows clustered in a few documents amortise properly, and
a whole book's rows — many more of them than it has documents — cluster. None of
it changes the decision — it is the same conclusion with more margin — but "the
cache amortised ~1 ms" understates what the seam is actually for.

### Null is a real answer

A missing locator, or one whose `locator_source_hash` no longer matches the
book's EPUB, is answered as **unplaceable**. No read path falls back to deriving
one.

> **Amended by *Amendment 22*.** Every read path derives the Locator it serves.

> **Amended by *Amendment 20*.** A highlight's missing Locator means only that
> its range has no single Locator, not that the book cannot place the highlight.

**That includes `web_reading_positions`.** *Amendment 3* specifies that table
without a source hash, and it needs one on the same terms as the columns #839
adds. Its locator is candidate 1 of *Amendment 4*'s resume answer and wins ties
against the session row that #839 *does* give a hash, so without one the
browser's own position would be the one locator in the system that cannot be
told it is stale — restored confidently into an EPUB it no longer describes,
which is the failure §5 exists to prevent. The table is new in #830, so this is
a line of its spec rather than a migration.

This is the load-bearing half of the reversal rather than a caveat on it. A
fallback would put the bytes, the parse, the port and the failure handling back
on every read path for the rare row — the whole of the complexity this amendment
removes, kept alive for the case that exercises it least and is hardest to test.
§5 already holds that the honest answer to "we cannot locate this" is to say so
per item; a stale locator is one more shape of that. Backfill is what keeps null
rare: R4.2 (#839) fills the columns wherever `position` is already filled, at
sync and for the whole book when an EPUB arrives.

> **Amended by *Amendment 20*.** A highlight's missing Locator means only that
> its range has no single Locator. A derivation that raises for a new highlight
> fails the sync instead of storing a null.

### Open: a failed reverse conversion is still a rejected write

*Explicitly NOT adopted* holds that a browser selection whose derived xpointer
does not match the selected text is a failed write rather than a stored guess.
That rule was written when the only writer was a sync that could resend. With
the browser as a first-class writer it means **the reader loses a highlight they
just made**, on a page still showing the text they selected — a worse trade, and
one they cannot act on.

No R4 ticket writes a browser-made highlight — R4.5/R4.6 draw and jump to ones
ingest already placed — so the rule bites first in M4 (#749). The reverse
conversion R4.4 (#830) does ship is a *reading position*, where *Amendment 3*'s
`PROGRESSION` floor already accepts an approximate anchor.

The alternatives each carry a cost §1 was written to avoid: storing the locator
with a null xpointer defers the failure to whenever KOReader next reads the
book, and storing a low-confidence xpointer marked as such puts a guess in the
canonical column. **This amendment does not settle it.** The rejection stands
provisionally, #830 implements it and is asked to make it easy to find, and it
must be settled before M4 (#749) ships.

> **Settled by *Amendment 7* (2026-09-15).** The rejection stands, at a floor of
> a quote matched in exactly one place, and #751 implements it as a 422.

### Which tickets carry this

| Ticket | What it lands |
| --- | --- |
| #828 (R4.1) | The anchor port and its `xpoint-cfi` adapter, batch-shaped, storing nothing; this amendment |
| #839 (R4.2) | The locator columns, their `locator_source_hash`, and the backfill |
| #830 (R4.4) | The one route that still converts at write time |

## Amendment 7: a failed reverse conversion stays a rejected write

- **Date:** 2026-09-15
- **Resolves:** the question *Amendment 6* left open, in time for M4 (#749)
- **Carried by:** #751 (M4.2), the first ticket that writes a browser-made highlight

*Amendment 6* asked whether a browser selection whose conversion cannot be
trusted should still be refused, now that refusing costs the reader a highlight
they just made rather than a sync a retry. **It should. The rejection stands,
and M4.2 implements it as a 422.**

### Why the alternatives are worse than the loss they avoid

Both alternatives *Amendment 6* named put the failure somewhere the reader
cannot see it, which is the trade §1 and §5 exist to refuse:

- **A locator with a null xpointer** is a highlight that exists on the web and
  nowhere else. Its author would find out when KOReader next opened the book and
  the passage was not marked — long after the page they made it on was closed,
  and with nothing to act on.
- **A low-confidence xpointer, marked as such**, puts a guess in the canonical
  column. Everything downstream reads that column without asking how it got
  there: the e-reader draws it, chapter attribution files it, the position
  orders it. One flag would have to be honoured in every one of those places
  forever.

A refusal costs one selection, now, on a page still showing the text — the one
moment the reader can do something about it, by selecting again.

### What it costs in practice, and why that is small

The floor is a **quote matched in exactly one place** (`HIGHLIGHT_ONLY`), and a
selection arrives with the context the same EPUB gave the browser moments
earlier, so a correct one normally comes back at `BOTH_CONTEXTS` — or
`ONE_CONTEXT` where it abuts the edge of its resource. What the floor refuses is
`AMBIGUOUS`, the same words several times over with neither context settling
which, and `FUZZY`, words not in the resource as written. Both would anchor the
highlight over text the reader never selected.

A selection anchored on an element or a progression rather than a quote is
refused whatever its grade: those are how a *reading position* survives a page
turn that names nothing (*Amendment 3*), and a highlight that quotes nothing has
no passage to be.

Note the asymmetry this leaves, and that it is deliberate. A reading position
takes an approximate anchor because refusing one would refuse to record reading
at all; a highlight does not, because a highlight is a claim about *these words*
and a reader who loses one knows immediately.

### Not adopted here

Nothing about a **stored** locator changes: #839's columns, their source hash
and the null-is-a-real-answer rule stand as *Amendment 6* wrote them. This
settles only what happens when the conversion at write time will not carry.

> **Amended by *Amendment 13*.** The source hash is dropped.

## Amendment 8: the browser writes a narrower selector than Readium generates

- **Date:** 2026-09-15
- **Resolves:** #750 (M4.1, part of epic #749)
- **Narrows:** *Amendment 2*'s *Rejected: dropping `allow-scripts`*

§2 says a selection made in the browser produces a locator. This settles what
that locator's `cssSelector` looks like, now that something generates one.

### The write path does not use Readium's generator

*Amendment 2* says Readium injects `css-selector-generator` into every document
"and that is what turns a browser selection into a Locator". The first half is
still true and is still a reason `allow-scripts` stays — Readium's own
`findFirstVisibleLocator` and its tap events are built on that generator, and
without scripts none of the injection machinery runs at all. The second half is
not what M4.1 shipped.

**The selector is generated by our own helper**
(`frontend/src/components/reader/selectionLocator.ts`), in a deliberately narrow
dialect: an id or `body` at the root, `tag:nth-child(n)` for every step below
it, and an id that would need escaping passed over rather than escaped.

The reason is that the two ends of the round trip do not resolve selectors the
same way. The browser resolves with `querySelector`; the backend resolves with
`xpoint_cfi.css_selector.resolve_selector` against a parsed EPUB, which is a
reimplementation rather than a browser engine. Readium's generator is
configured (in `findFirstVisibleLocator`) with
`["tag", "id", "class", "nthchild", "nthoftype", "attribute"]` and will happily
emit class- and attribute-matching selectors; nothing establishes that the
backend's resolver reads those. The narrow dialect is the one the *derived*
locators already travel in and the one the resolver's tests exercise, so a
browser-made locator and an ingest-made locator now name elements the same way.

This costs longer selectors in documents with few ids. That is the cheaper
failure: a selector that is merely verbose still resolves, and a selector the
far end cannot read anchors a highlight nowhere.

### Settled: a collapsed quote is the text `xpoint-cfi` matches

*Opened and settled 2026-09-15, checked against `xpoint-cfi` v0.1.0 and fixed in
v0.1.1.*

The helper collapses runs of whitespace to single spaces in `text.before`,
`text.highlight` and `text.after`. The library compares the same way:
`locator_to_xpoint_range` hands the quote to `find_quote`, which runs the
resource text through `normalize_with_map` and the quote and both contexts
through `normalize_for_comparison`. Each collapses whitespace, turns no-break
spaces into spaces, and drops soft hyphens and zero-width characters, so
collapsing in the browser is harmless rather than required.

Context length does not matter either. A context confirms a match by ending
where the quote starts, or starting where it ends, checked with
`endswith`/`startswith` in both directions, so 40 characters confirms as well as
more; the library's own derived locators carry 40. `POINT_CONTEXT_CHARS` (120)
and the `_first_run`/`_last_run` helpers this section first cited belong to the
backend adapter (`xpoint_cfi_position_anchor_service.py`), where they build
fallback anchors from an element or a `progression`, and play no part in
matching a quote.

The check did find a difference in *what the text is*. The library puts a
newline between consecutive block elements whether or not the markup has
whitespace there, following KOReader's highlight export; a DOM has no text
between `</p><p>`, so `Range.toString()` puts nothing. In an EPUB shipped
without indentation a selection read `here.Second` where the library held
`here.\nSecond`: a quote crossing the break came back `FUZZY`, a character off
at each end, and a context crossing it confirmed nothing.

**That is the library's convention to absorb, not every browser client's to
imitate.** v0.1.1 retries a match weaker than `BOTH_CONTEXTS` over the resource
text without its block separators — the text a DOM holds — and keeps the
stronger match. The helper keeps plain `Range.toString()` and drops only U+FEFF,
which JavaScript's `\s` treats as whitespace and the library deletes.

Measured by replaying about 7,150 random browser-style selections through
`locator_to_xpoint_range` across the library's 13 test books: v0.1.0 placed
7,124 at `BOTH_CONTEXTS` and 3 on the wrong text, all at block breaks; v0.1.1
places 7,135 and none on the wrong text.

## Amendment 9: Page Views are measured in the frame

**Date:** 2026-11-27. **Decided in:** #1020, part of map #1010.

A Page View records the start and end of each screen the reader saw, and how
long it stayed on screen. Chapter Coverage and book progress are computed from
them, so they need the place the text on screen begins and ends, not the
approximate place a reading position settles for.

The Web Reader therefore measures both in the frame on each settled page: the
first and last text on screen, found with `caretPositionFromPoint`, sent as a
quote plus a `cssSelector`. The backend resolves them through the anchor
service at `QUOTE` or `ELEMENT` confidence.

*Amendment 3* rejected scraping the iframe's DOM on every page turn. That
rejection was about the reading position, which tolerates `PROGRESSION`
because a position that is off costs only a moment finding one's place. It
does not cover Page Views. Readium's `progression` divides by
`scrollWidth − innerWidth`, so the last page of a resource always reports
`1.0`, and the backend reads a layout fraction as a character fraction. Both
errors are largest at a chapter's end, which is where a chapter would cross the
Read Chapter threshold. The reading position keeps *Amendment 3*'s rule.

## Amendment 10: a session opens with the book, so its Page Views fit it

**Date:** 2026-11-27. **Decided in:** #1022, part of map #1010. **Built by:** #1031
(the session rules) and #1032 (the Page Views they make room for).

Page Views ride on the reading-position `PUT` and must fit inside their
session's start and end. Three rules of *Amendment 3* made that impossible, and
this amendment replaces them.

> **Amended by *Amendment 11*.** A Page View no longer has to fit inside its
> session. The three session rules below still hold.

> **Amended by *Amendment 21*.** None of the three holds: a session begins with
> its first Page View, nothing deletes it on close, and the reader sends neither
> an `opening` nor a `closing` write.

- **A session starts when the book opens.** The frontend sends an
  `opening: true` write with the position the book opened at, and that write
  starts a session even though the position did not move. Under the old rule
  the session started on the first write after a page turn, at least 5 s after
  the first page appeared, so every session's first Page Views came before its
  start.
- **The `closing` write cleans up.** A session shorter than
  `MINIMUM_READING_SESSION_DURATION`, or whose start and end positions are equal,
  is deleted on its `closing` write, with its Page Views by cascade.
  (*Amendment 15* replaces "start and end positions are equal" with "has no Page
  View".) These are
  the filters the KOReader sync applies, so opening a book and closing it again
  still leaves no row. A tab that dies without its `closing` write leaves the
  row behind. A session still ends by not being extended; only the cleanup runs.
- **A jump back across the book extends the old sitting to the jump.** On a
  backward jump of more than a quarter of the book, the old session is extended
  to `now` and takes the write's Page Views; the new session starts with none.
  An idle gap is unchanged: the old session is not extended, and Page Views that
  fit neither session are dropped.

  > **Amended by *Amendment 15*.** A backward jump no longer ends the sitting.

  > **Amended by *Amendment 11*.** After an idle gap the old session takes the
  > write's Page Views, still unextended, and the new session starts with none.

"Neither clock measures reading" still holds. A session's start and end stay on
the server's clock, and each Page View's time is sent as an offset from the
send (`shown_ms_before_send`), which the server turns into `now − offset`.

> **Amended by *Amendment 19*.** Reading time comes from the browser's Page View
> durations. Start and end stay on the server's clock.

## Amendment 11: a Page View need not fit its session

**Date:** 2026-11-30.

*Amendment 10* required every Page View to fall inside its session's start and
end, with 2 s of tolerance. That rule guards nothing in either reader:

- **KOReader** builds a session and its Page Views from one clock in one
  module, so they fit by construction. The only way to break the rule is a
  device clock step, and then the rule throws away real reading.
- **The Web Reader** places both on the server's clock. The tolerance only
  absorbed the latency between two requests.

So a Page View goes to the session its write belongs to, wherever its time
falls. In the Web Reader, a write that ends a sitting gives that sitting its
batch, and the next sitting starts with none:

- **KOReader:** the session it is synced inside.
- **Web Reader, ordinary write:** the session the write extends or begins.
- **Web Reader, after an idle gap:** the session that went idle, without
  extending it. A tab left in the background and closed later still has its
  last screen in the batch, and that screen belongs to the old sitting.
- **Web Reader, backward jump:** the old session, extended to the jump, as
  *Amendment 10* has it. (*Amendment 15*: there is no backward jump any more; the
  write is an ordinary one.)
- **Web Reader, overtaken write:** the session the stored position points at,
  without rewriting that session's row.

What still drops a Page View: no session to take it, ends that do not resolve
in the book, an end before its start, or a time a client cannot mean. A Page View lasts between
zero and one day, and a Web Reader screen was shown at most one day before its
write. A dropped Page View is logged and never fails the request.

> **Amended by *Amendment 19*.** A Web Reader Page View on screen longer than the
> idle gap is dropped too.

> **Amended by *Amendment 21*.** A Web Reader Page View goes to the session its
> own time puts it in, whichever write carried it, and one shown before the
> reader's latest session began is dropped as `late`. The three Web Reader cases
> above are gone.

## Amendment 12: the Character Offset is the derived ordering coordinate

**Date:** 2026-12-02. **Decided in:** #1068, part of #1064.

Two coordinates were derived from the xpointer: `Position`, an element's index
in document order with a character index inside it, and the Character Offset.
Every comparison now runs on the Character Offset, and `Position` leaves the
code and the database. The migration that drops its columns first refuses to
run until every highlight, and every book with an EPUB, is counted by the
current rule; a highlight's offsets are then required. The xpointer is still
canonical.

- **Order.** A book's highlights are listed by start offset, then end offset,
  then id. A Web Reader highlight sorts in its place rather than after every
  E-reader highlight of its chapter, and two places in different text nodes of
  one element sort in document order.
- **Progress** is `round(reading offset / books.total_characters * 100)`,
  capped at 100. The reading offset is the end offset of the book's latest
  Reading Session. Progress is unknown when there is no reading offset or the
  book has no text. It follows the amount of text read, not the number of elements.
- **No backfill on a position write.** A reading-position write no longer
  measures the book's length on the way past, as *Amendment 3* had it. The
  length is `books.total_characters`, counted when the book is created and
  recounted by the offsets job.
- **The jump back** that starts a new Reading Session is measured in Character
  Offsets: from the session's end offset back to the place written, as a share
  of `books.total_characters`. (*Amendment 15* removes the jump back.)
- **A highlight belongs to a session** when its start offset lies between the
  session's start and end offsets, both included. A session that ends behind
  where it began links nothing. (*Amendment 16* replaces this rule.)
- **A Web Reader highlight's chapter** is the chapter whose offset range holds
  the highlight's start offset.

### Accepted gap

A session's end offset is that of its stored xpoint range, and a write in an
earlier spine document than the range's end leaves the range as it is. A Web
Reader user who pages back into an earlier spine document within one Reading
Session keeps the later end offset until they read on into that later document,
so progress and the jump-back check lag behind the reader. #1063 closes this.

> **Closed by *Amendment 15*** for the Web Reader: every write sets where the
> session stopped, in any spine document.

## Amendment 13: a stored Locator carries no source hash

**Date:** 2026-12-02. **Decided in:** #1069, part of #1064.

*Amendment 6* gave every stored Locator a `locator_source_hash` and had each
read compare it with `book_publications.content_hash`, so that a Locator
derived from a replaced EPUB would be withheld. The three hash columns, the
comparisons and `highlights.locator_confidence` are dropped.

- **A book's EPUB is never replaced.** An upload for a book that already has an
  EPUB is refused, an EPUB is deleted only with its book, and one use case
  writes the file. A stored Locator therefore always describes the file the
  book holds, and the comparison could not fail.
- **Null is still a real answer.** A highlight or a session end without a
  Locator is answered as unplaceable, and no read derives one.

  > **Amended by *Amendment 20*.** A highlight without a Locator is one whose
  > range has no single Locator, not one the book cannot place.
- **A highlight in a book with no publication row** is still answered
  `no_ebook`. The resume read no longer looks at the publication row: a stored
  place is served whether or not the index exists, since the reader derives a
  missing index when it opens the book.

  > **Amended by *Amendment 18*.** The highlight Locator reads no longer look at
  > the publication row either, and no longer answer `no_ebook`.
- **`locator_confidence` had no reader.** A browser selection that resolves
  below the floor is rejected (*Amendment 7*), so the stored grade only ever
  said that the write was accepted.
- **`reading_sessions.start_locator` is kept, and nothing reads it.** A session
  stores a start and an end for its xpointers and its Character Offsets, every
  write path converts both endpoints in one batch, and opening a book where a
  session began needs a Locator. It is derivable from the start xpointer and
  the EPUB.
- **`book_publications.content_hash` stays.** It versions the publication's
  served resources.

Supporting replacement later means deriving every Locator of the book again
when the file changes, which `BackfillBookLocatorsUseCase` already does in the
offsets recompute.

## Amendment 14: the conversion moves to crossbill-location

**Date:** 2026-12-03. **Decided in:** #1088, part of #1070.

The backend no longer uses `xpoint-cfi`. Conversion between stored xpointers and
Readium Locators moves to `crossbill-location` 1.3.1, which already counts the
Character Offsets (*Amendment 12*). Where this amendment and an earlier section
disagree, this amendment holds; earlier sections that name `xpoint-cfi` record
how the code worked then.

- **One port.** `BookOffsetsServiceProtocol` and `PositionAnchorServiceProtocol`
  become `BookLocationsServiceProtocol`. Its `open` parses an EPUB once, and the
  opened `BookLocations` answers `offset_of`, `range_of`, `locator_of`,
  `caret_locator_of` and `place`, one item per call. A bulk caller loops off the
  event loop through `each_in_thread`. A Web Reader write parses the EPUB once.
- **`place` returns a `Placement`:** the xpointer range, the Character Offsets
  and a confidence, all from one resolved span. A Locator the book cannot place
  raises `LocatorNotFoundError`. `locator_of` and `caret_locator_of` answer
  `None` for an xpointer that does not resolve and for a span one Locator cannot
  name.
- **Three confidences replace five.** `EXACT`, `AMBIGUOUS` and `APPROXIMATE`
  mirror the library's; `AnchorSource` is gone. A new highlight and a Page View
  accept `EXACT` only. A reading position accepts `EXACT` or `APPROXIMATE` and
  refuses `AMBIGUOUS`. No caller accepts less than it did: a fuzzy quote match,
  which no longer exists, was below every floor.
- **No element fallback.** A Locator resolves by its quote, or by its
  progression when it has no text. `cssSelector` and `fragments` are ignored, so
  a reading position with neither text nor a progression is refused. This
  replaces the element evidence of *Amendment 3*.
- **`verify_locator` is removed.** Nothing called it outside tests.
- **What a derived Locator looks like changes.** `text.highlight` is the
  rendered text with whitespace collapsed and one `"\n"` between blocks, and
  `progression` counts characters under the offset rule. `cssSelector` keeps the
  narrow form of *Amendment 8*. `href` must be the container path. New
  xpointers use crengine's spelling (`div`, not `div[1]`), so compare stored
  rows by offsets, not by strings.
- **A whole book is read at once.** The library parses every spine document when
  the EPUB is opened, so a document that cannot be read makes the book
  unreadable rather than failing only the positions inside it.

Stored Locators are re-derived by a migration that runs the Readium backfill
again, once the Web Reader check confirms that Readium draws a highlight from
collapsed text.

> **Since #1094** no migration derives a Locator. The worker's offsets recompute
> derives a book's Locators again along with its offsets, and records the rule
> only once both are stored, so a change of the counting rule brings the Locators
> along. Migration 094 marks every book for that recompute in place of 091's
> backfill, and a Locator the Web Reader wrote is left as the browser sent it.

> **Amended by *Amendment 22*.** The recompute derives no Locator, and a Web Reader
> highlight's Locator is derived from its xpoints like any other's.

## Amendment 15: a Web Reader session ends only by closing or going idle

**Date:** 2026-12-05. **Decided in:** #1114, part of #1063.

A Reading Session is the set of its Page Views, not a range from where it began
to where it stopped (#1063). The Web Reader kept a session's range honest with
three rules that only a range needed, and this amendment removes them. It
revises *Amendment 3*'s "A jump back across the book is a new sitting" and its
pages, *Amendment 10*'s cleanup filter and jump-back rule, and *Amendment 12*'s
jump back.

- **No jump-back split.** A Reading Session ends when the reader closes the
  book or when no write arrives for `WEB_READING_SESSION_IDLE_SECONDS`. A
  reader who jumps from the last chapter to the first stays in one session, and
  its Page Views go to that session. Starting a finished book again without a
  break is one session too; its Page Views say which text was read, so it
  claims no pages it did not show.
- **Where the session stopped follows the reader.** Each write that moved the
  stored position, and each `opening` write, sets the session's stopping place
  to the place written, backwards as well as forwards and in any spine
  document. Progress and resume therefore show where the reader is, not the
  furthest they reached. A write that moved no position still extends the
  session and leaves the stopping place where it was: the position it carries
  may be one another tab left long ago.
- **No synthetic page.** The request no longer declares `locations.position`,
  the browser does not send it, and a Web Reader session stores no
  `start_page` or `end_page`. *Amendment 3* stored them because the activity
  grid counted pages only when every session of a book had them. That rule
  (`ActivityUnitRule`) is gone since #1061: pages read are counted from the
  characters of a session's Page Views, in standard pages of 1,500 characters.
- **The closing write keeps a session by the KOReader sync's rule.** A session
  is deleted on its `closing` write when it lasted less than
  `MINIMUM_READING_SESSION_DURATION` or has no Page View, counting the Page
  Views earlier writes of the session stored. Where it began and stopped no
  longer matters.

  > **Amended by *Amendment 19*.** The minimum is compared with the session's
  > Page View time, not with how long it lasted.

The session still records where it began (`start_xpoint`, `start_offset`,
`start_locator`). Nothing reads them, and #1116 drops them.

> **Amended by *Amendment 21*.** A session ends only by going idle, and stops
> where the last Page View shown starts, not at the position written. No write
> deletes a Web Reader session.

## Amendment 16: a Reading Session links the highlights on its Page Views

**Date:** 2026-12-05. **Decided in:** #1115, part of #1063.

A Reading Session is the set of pages the reader had on screen, so the
highlights that belong to it are the ones made on those screens. This replaces
the start-to-end rule of *Amendment 12*.

- **The rule.** A session is linked to the highlights of its book whose start
  offset lies inside one of its Page Views, as a half-open range: a
  highlight starting where a screen ends belongs to the next screen. Every
  Page View counts, however short: a highlight is made on the screen that is
  showing, whether or not it stayed long enough to read. A deleted highlight is
  linked too and hidden on read, so one a later sync restores shows again.
- **Linking happens where Page Views are stored**, in the same commit, so both
  readers share it. The KOReader sync links each session it creates; the Web
  Reader links on every write that stores Page Views on a sitting, and a page
  shown again links nothing new.
- **A highlight that reaches the server after its session's Page Views** is not
  linked to that session. The plugin syncs a book's highlights before its
  sessions, and the Web Reader sends a Page View only once its screen has ended,
  by which time a highlight made on that screen is normally saved.
- **Existing links are deleted** by migration 099 and not rebuilt: exact links
  for old sessions are not needed.
- **Not by time.** `highlights.datetime` is device-local time without a zone,
  so it cannot be placed inside a session's time span.

## Amendment 17: a Reading Session stores one required stopping place

**Date:** 2026-12-05. **Decided in:** #1116, part of #1063.

Migration 100 drops `start_xpoint`, `start_offset`, `start_locator`,
`start_page` and `end_page` from `reading_sessions`, and makes `end_xpoint`,
`end_offset`, `end_locator` and `device_id` required. It refuses to run, naming
the rows, while a session lacks any of the four; a Locator stored as the JSON
value null counts as lacking. This drops the `start_locator` that *Amendment 13*
kept, and ends *Amendment 6*'s "Null is a real answer" for where a session
stopped.

- **The stop's Locator cannot fail to derive.** A KOReader session stops at the
  start of the Page View shown last. The resolve that placed that Page View
  resolves the same xpoint, and a caret lies in one spine document, so
  `crossbill-location` always writes its Locator: `Caret.locator` is required.
  The Web Reader stores the Locator the browser sent, in the same write as the
  session row.

  > **Amended by *Amendment 21*.** A Web Reader session stops where a KOReader
  > one does, and its Locator is derived the same way. An exception from the derivation now fails the sync instead of
  storing a session without a Locator.

  > **Amended by *Amendment 22*.** No sync derives the stop's Locator; resume
  > derives it when it serves the stop.
- **The recompute keeps a stop it cannot place.** A session whose stopping
  xpoint the EPUB does not place is a fault, as for a web reading position: it
  is logged as `session_not_placed` and keeps its offset and Locator.
- **Every session names its device.** The sync's `device_id` is required. Every
  plugin at the 0.17.0 minimum sends one, so the minimum stays.
- **Resume weighs every session but the Web Reader's own**, and each carries a
  Locator. The resume response loses `unresolved`: no stored place lacks its
  Locator, so the reader is told their place was lost only when the navigator
  cannot place it.

> **Amended by *Amendment 22*.** `end_locator` is dropped. Resume derives the caret Locator of
> the latest session's stop when that session wins.

## Amendment 18: a highlight's stored Locator is served without a reason

**Date:** 2026-12-06. **Decided in:** #1110.

The highlight Locator reads (`GET /books/{book_id}/highlight-locators` and
`GET /highlights/{highlight_id}/locator`) no longer look at the publication
row, and no longer give a reason for a missing Locator. The `unavailable` field
and both of its values, `no_ebook` and `unresolved`, are dropped. This brings
them in line with the resume read under *Amendment 13*.

- **A stored Locator is served whether or not the book has a publication row.**
  The Locator is stored on the highlight at ingest, so serving it needs nothing
  from the index, and the reader derives a missing index when it opens the
  book. Every book has its EPUB, so `no_ebook` named a state that cannot occur;
  what it reported was a missing cache row.
- **An unplaceable highlight is answered by its id alone.** The `locator` is
  absent when none could be derived. With one reason left, `unresolved` said
  nothing that the missing Locator does not.

  > **Amended by *Amendment 20*.** The `locator` is absent only when the
  > highlight's range has no single Locator.
- **An unknown book or highlight still answers 404.**

> **Amended by *Amendment 22*.** Both reads derive each Locator from the highlight's
> xpoints against the book's EPUB.

## Amendment 19: reading time is the sum of a session's Page View durations

**Date:** 2026-12-06. **Decided in:** #1123.

A Reading Session's reading time is the sum of the durations of all its Page
Views (`page_views.duration_ms`), derived on read. It is no longer the span from
`start_time` to `end_time`. This revises *Amendment 3*'s "Neither clock measures
reading" for the Web Reader, what drops a Page View in *Amendment 11* and the
last bullet of *Amendment 15*, and removes *Amendment 3*'s heartbeat ("It is
kept alive while the reader is on one page").

- **Every Page View counts.** A page flicked past was on screen, and its time is
  reading time, though it did not stay long enough to read. That test judges
  which text was read, for Pages Read and Chapter Coverage, and nothing else.
- **Start and end keep their meaning.** `start_time` is when the session began
  and `end_time` when it was last heard of. They still decide the day a session
  falls on, the order of sessions, resume, `content_hash` and the Web Reader's
  idle gap. No column changes and nothing is migrated.
- **Where the numbers show.** A book's total and average reading time, the
  library's time read today and in all, and the session list's new
  `reading_seconds` are all summed from Page Views.
- **A session is kept by its Page View time.** Both readers refuse a session
  whose Page Views add up to less than `MINIMUM_READING_SESSION_DURATION`. A
  KOReader sync counts the Page Views the book placed. The Web Reader's closing
  write counts those earlier writes of the session stored and its own. A session
  without a Page View has no time, so it is refused for that reason alone.

  > **Amended by *Amendment 21*.** Only the KOReader sync refuses a session. A
  > Web Reader session is kept from its first Page View.
- **The Web Reader's time comes from the browser.** *Amendment 3* kept every
  measure of a Web Reader session on the server's clock, so no client could be
  credited with time it did not spend. Reading time now comes from the browser's
  `duration_ms`, which the server bounds per Page View to the idle gap (below).
  A client can claim at most that much per Page View it sends.
- **The Web Reader has no heartbeat.** It re-sent the position every ten minutes
  while the tab was visible, only so that the idle gap would not cut a session
  while the reader stayed on one page. Reading time does not depend on the
  session's span, so the reader writes only when the book opens, when it
  settles on a new place or is hidden with a move still waiting, and when the
  reader leaves.

  > **Amended by *Amendment 21*.** It no longer writes when the book opens.
- **The idle gap only cuts one session from the next.** A write arriving more
  than `WEB_READING_SESSION_IDLE_SECONDS` (30 minutes) after the open session's
  end begins a new session, and the old one takes the write's Page Views
  without being extended (*Amendment 11*).

  > **Amended by *Amendment 21*.** The gap is measured from each Page View's
  > own time, and a write's Page Views can fall on both sides of it.
- **A Web Reader Page View longer than the idle gap is dropped**, and logged
  like one the book cannot place. One exactly as long as the gap is kept.
  KOReader does the same: a page turn more than its own 30-minute gap after the
  last activity ends the session at that activity and drops the Page View still
  on screen, whose time is the gap rather than reading. In both readers, a page
  on screen longer than the gap is not reading. The day-long bound of
  *Amendment 11* still holds for every Page View: the plugin bounds what
  KOReader uploads, and a session older than Page Views carries one as long as
  the session.

The KOReader sync's request and response do not change.

### Accepted costs

- **A Page View that is lost takes its time with it.** One the book cannot
  place is dropped (*Amendment 11*), and the offsets recompute deletes one it
  cannot place again. Its session's reading time shrinks by that much.
- **A tab killed while hidden loses its open Page View.** The browser sends a
  Page View once its screen has ended. A tab the system discards in the
  background never sends the one that was showing.
- **A reader who stays on one visible page longer than the idle gap loses that
  page.** The next write begins a new session, and the long Page View's time is
  not counted in either.
- **A session begun after an idle gap starts at the server's clock**, a write
  debounce (5 s) after the reader landed on the page that began it.

## Amendment 20: a highlight's missing Locator has one meaning

**Date:** 2026-12-07. **Decided in:** #1149.

A null `highlights.locator` means only that the highlight's range has no single
Locator: its ends lie in two spine documents, and a Readium Locator names one
`href`. It no longer also means "not computed". This narrows *Amendment 6*'s
"Null is a real answer" for highlights, and ends the reading of that amendment
under which a Locator that will not derive never fails a sync. *Amendment 17*
made the same choice for where a session stopped.

- **A new highlight is inserted with its Locator in one write.** The KOReader
  sync derives the Locators of its new highlights before it inserts, revives or
  edits a highlight, and the Web Reader passes the browser's Locator to the same
  insert. No insert can skip the Locator.
- **A range with no single Locator syncs as before.** `locator_of` answers
  `None` for it, the highlight is stored with its offsets and a null Locator,
  and the sync succeeds.
- **A derivation that raises fails the sync.** `locator_of` answers `None` for
  every legitimate absent case, so an exception is a defect in the derivation.
  The sync fails: it inserts no highlight and applies no revival or device
  edit. The removals it withheld and the highlight styles it created are already
  committed, and a resent sync finds them as they are. The plugin sends the
  highlights again on its next sync. Storing them with a null would record "no
  single Locator" for ranges that have one, and nothing would correct it until
  the next counting-rule change.

  > **Updated 2026-12-10.** A sync no longer creates highlight styles: a
  > highlight carries its own colour and drawing style. See ADR-0005.
- **The whole-book recompute is unchanged.** It is all-or-nothing: a failure is
  logged, writes no Locator, keeps the previous ones and leaves the book
  unmarked for the next run.
- **No read derives a Locator.** The highlight Locator reads serve the column
  and never open the EPUB.

> **Amended by *Amendment 22*.** The column is dropped and the reads derive. A missing
> Locator still means only that the range has no single Locator, and a derivation
> that raises fails the read rather than the sync.

### Accepted cost

- **A defect in the derivation blocks a book's whole sync** until it is fixed.
  The plugin sends every highlight of the book on each sync and stops the
  book's sync when the upload fails, so its reading sessions, flashcards and
  the pull of server changes wait as well. Everything stays on the device and
  arrives with the first sync after the fix.

## Amendment 21: one recorder, and Page Views placed by their own time

**Date:** 2026-12-11. **Decided in:** #1227.

The KOReader sync and the Web Reader each turned Page Views into Reading
Sessions their own way, and the Web Reader's way followed the order and kind of
its writes: an opening write began a session, a closing write ended or deleted
it, and a write's Page Views went to the session that write belonged to. Now one
recorder records both readers' sessions, and a Web Reader session is made from
its Page Views' own times. This revises the session rules and the open-session
pointer of *Amendment 3*, all of *Amendment 10*, the Web Reader cases of
*Amendment 11*, *Amendment 15*, the Web Reader stop of *Amendment 17*, and the
Web Reader minimum, the opening write and the idle gap of *Amendment 19*.

### One recorder, one commit

- **`ReadingSessionRecorder` records every session**, through a store that
  never commits. Each use case commits once, through the `Transaction` port: the
  KOReader sync after all of a book's sessions, and the position write after the
  position and its Page Views. A Web Reader write that fails stores neither.
- **Each reader places its own Page Views first**, through
  `place_reported_page_views`: KOReader reports xpoint ranges and the Web Reader
  Locator pairs. The recorder takes only placed Page Views. A Page View that
  cannot be placed is refused and logged as `refusing_page_view` with one reason:
  `not_in_book`, `not_exact`, `end_before_start`, `outside_shown_window` or
  `longer_than_limit`, and `late` in the Web Reader (below).
- **Every session stops where the last Page View shown starts**, and its stop
  Locator is derived from that place. In the Web Reader it is the last shown of
  the write that grew the session. The Web Reader no longer stores the Locator the
  browser sent on a session; that Locator stays on the reading position. Checked
  on 2026-12-11 across 13 EPUBs: the caret's offset equals the Page View's start
  offset at all 7,363 places sampled, so a session's end offset and its Locator
  name one place.

  > **Amended by *Amendment 22*.** The recorder derives no stop Locator and the
  > session stores none.

### The KOReader sync is unchanged

It records whole sessions. Each is kept or refused: its end before its start,
no Page View, or Page Views on screen for less than
`MINIMUM_READING_SESSION_DURATION` (`TOO_SHORT`). A session whose
`content_hash` is already stored is a duplicate. The request, the response and
the plugin minimum do not change.

### The Web Reader: a Page View goes where its time puts it

- **The latest session decides.** A write's Page Views are taken in the order
  shown. Each joins the reader's latest Web Reader session of the book when shown
  no more than `WEB_READING_SESSION_IDLE_SECONDS` after that session's end, and
  moves the end forward; otherwise it begins a new session, which the next ones
  are measured against. A write that spans a gap is split at it.
- **A Page View shown before the latest session began is late, and refused.** A
  session begun since stands between it and any session it could join. Only two
  tabs writing out of order produce one.
- **Which write carried a Page View does not matter.** An overtaken write's Page
  Views are assigned like any other's. A write without Page Views records no
  session, so opening a book records nothing until its first screen ends.
- **A session runs from its first Page View's `shown_at` to its last one's
  end.** Both are on the server's clock: the server turns each
  `shown_ms_before_send` into `now − offset`.
- **No `opening` or `closing`.** The request has neither field, and a client that
  still sends them is answered as if it had not. The reader writes when it
  settles on a new place, when it is hidden with a move still waiting, and when
  the reader leaves, with the position the book opened at if they never moved.
- **No open-session pointer.** Migration 116 drops
  `web_reading_positions.reading_session_id`. The latest session is the reader's
  Web Reader session of the book with the latest `start_time`.
- **No minimum.** A Web Reader session is kept from its first Page View. A
  session that can still grow has no moment at which it is finished, so there is
  none at which to judge it.
- **Two tabs do not race.** The position upsert locks the reader's row for the
  book until the commit, even for a write it does not apply, so two writes for
  one book assign their Page Views one after the other. Verified on Postgres 18.

### Not adopted

- **Comparing a Page View with the end of the latest Page View** to call it late.
  Each write's `shown_at` comes from that request's arrival, so network latency
  moves it, and two screens shown back to back can appear to overlap. Comparing
  with the session's start leaves that noise inside the session.
- **A stored summary of a session's Page Views** to judge where the next one
  goes. The session row's `start_time` and `end_time` are enough.
- **Placement in the recorder.** The two readers report different shapes, and
  each use case has already opened the book it places them in.

### Accepted costs

- **Progress lags one screen in the Web Reader.** A page turn reports the screen
  the reader left, so a session stops where that screen starts. The reading
  position itself is exact.
- **A late Page View loses its time.**
- **A book opened and closed at once keeps its one Page View** as a session,
  however short, now that the Web Reader has no minimum.

## Amendment 22: Locators are derived on read and never stored

**Date:** 2026-12-12. **Decided in:** #1228.

Storing Locators (*Amendment 6*) was justified by *Amendment 5*'s 561 ms for the
worst book, a cost inside `xpoint-cfi`'s Locator generation. `crossbill-location`
does not have it, and storing them needed a whole-book backfill in the recompute,
Locators landing in three commits and a stop Locator derived in two places.
This reverses *Amendment 6*, restates *Amendments 18* and *20* for a derived
Locator, drops the stop Locator of *Amendments 17* and *21*, and supersedes the
browser-Locator note under *Amendment 14*.

- **No Locator is stored.** Migration 117 drops `highlights.locator` and
  `reading_sessions.end_locator`, copying nothing: every one can be derived again
  from the xpoints.
- **The reads derive.** `GET /books/{book_id}/highlight-locators` and
  `GET /highlights/{highlight_id}/locator` read the book's EPUB once and derive
  each highlight's Locator from its xpoints. Resume derives the caret Locator of
  the latest KOReader session's stop, and reads the EPUB only when that session
  is later than the browser's position. Response shapes do not change.
- **Every highlight's Locator is derived from its xpoints**, Web Reader
  highlights included. The Locator the browser sent places the selection and is
  then discarded; *Amendment 14* confirmed Readium draws from the derived,
  whitespace-collapsed text.
- **The browser's reading position keeps its Locator.**
  `web_reading_positions.locator` is the browser's input, not a derived value.
- **A missing Locator keeps one meaning** (*Amendment 20*): the range has no
  single Locator, and the response carries none. A derivation that raises is a
  defect and fails the read, not the KOReader sync.
- **A stop that no longer resolves gives way.** Resume logs
  `resume_stop_not_placed` and answers the browser's position, or none.
- **No sync and no recompute derives a Locator.** The recompute derives offsets
  and Chapters, and commits them with the rule once per book.

### Accepted cost

Each highlight-Locator read, and each resume from a KOReader stop, parses the
book. Measured 2026-12-12 on the 41 dev EPUBs, single cold runs: `open()` takes
~90 ms median and 387 ms at worst (6.9 MB); `locator_of` for every highlight of
a book ~2 ms median and 15 ms at worst (159 highlights); `caret_locator_of`
0.1 ms. The EPUB fetch from storage is not measured. A defect in the derivation
breaks the Web Reader's drawing for that book instead of the KOReader sync. A
cache owned by `web_reader`, behind the same query ports, is the follow-up if
the cost is felt.
