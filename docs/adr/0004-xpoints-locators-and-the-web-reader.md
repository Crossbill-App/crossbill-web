# ADR-0004: xpoints, Locators and the Web Reader

- **Status:** Accepted
- **Date:** 2026-09-07, condensed 2026-12-12. Earlier wording, and the
  measurements behind it, are in this file's git history.
- **Applies to:** `backend/`, `frontend/`, and the `crossbill-location` library

The terms used here (xpoint, Character Offset, Locator, Placement, Caret, Stop,
Page View, Reading Session, Reading Position, Refusal) are defined in
`GLOSSARY.md`.

## Context

Two readers have to agree on where a passage is. KOReader writes xpoints and is
the reader most highlights come from. The Web Reader runs Readium, which speaks
Locators. Readium has no EPUB CFI support.

A book's EPUB is never replaced: an upload for a book that already has one is
refused, and an EPUB is deleted only with its book. Every value derived from a
book's EPUB therefore stays true for as long as the book exists.

## §1 The xpoint is canonical

Every place Crossbill stores is an xpoint, with the Character Offsets derived
from it: a Highlight's range, a Chapter's bounds, a Page View's ends, a Reading
Session's Stop. Whatever the Web Reader sends is placed, converted to xpoints,
before anything is written.

The xpoint is the string KOReader sends back to recognise its own highlights,
so it must survive any round trip. A Locator depends on the EPUB file it was
made against, and its CSS selector on how one engine walks the markup.

Rejected:

- **The Locator as the canonical position.** It ties every stored place to one
  rendering engine's view of the file, and KOReader cannot read it.
- **Both, canonically.** Two writable positions for one highlight, with no rule
  for which wins when they disagree.

## §2 Character Offsets order and measure

The Character Offset is the derived coordinate every comparison uses. A book's
highlights are listed by start offset, then end offset, then id, so a Web Reader
highlight sorts among the KOReader ones of its chapter. Progress is the latest
Reading Session's Stop offset as a share of `books.total_characters`. A Web
Reader highlight's Chapter is the one whose offset range holds its start.

Offsets are stored columns. The worker's offsets recompute fills them whenever
the counting rule changes, and records the rule's version per book once the
book's offsets are all written. A Chapter or Stop the EPUB no longer places is a
fault: the recompute logs it (`chapter_not_placed`, `reading_session_not_placed`)
and leaves its offset as it was.

## §3 Locators are derived when served and never stored

No table stores a Locator derived from an xpoint. The highlight Locator reads
(`GET /books/{book_id}/highlight-locators` and
`GET /highlights/{highlight_id}/locator`) open the book's EPUB once and derive
each highlight's Locator from its xpoints. Resume derives the Caret Locator of the
latest Stop (§15). A Cited Range's Locator is derived from the xpoints in the
request (§16). A Web Reader highlight's Locator is
derived like any other: the one the Web Reader sent places the selection and is
then discarded.

Creating a highlight in the Web Reader (`POST /books/{book_id}/highlights`) has
already opened the EPUB to place the selection, so a 201 answers with the new
highlight's Locator, derived from its xpoints in that same open. A 200, for a
passage the book already held, carries none, because the EPUB need not be read to
answer it. The Web Reader then asks `GET /highlights/{highlight_id}/locator`.

In a read, a missing Locator has one meaning: the range has no single Locator.
Either its ends lie in two spine documents, and a Readium Locator names one
`href`, or it names no place in the book. The response carries none. In the
create response a missing Locator says nothing about the range: the read does. A
derivation that raises is a defect. It fails the read, and it fails the creation
before anything is stored.

Rejected: **storing derived Locators.** It needs a whole-book backfill whenever
the counting rule changes, Locators written in several commits, and a Stop's
Locator derived in two places, to save a parse that `crossbill-location` makes
cheap.

**Accepted costs.**

- Each highlight-Locator read, and each resume from a Stop, parses the book.
  Measured 2026-12-12 on 41 EPUBs, single cold runs: opening a book takes
  about 90 ms median and 387 ms at worst (6.9 MB); deriving every highlight's
  Locator about 2 ms median and 15 ms at worst (159 highlights). The fetch from
  storage is not measured. If the cost is felt, the fix is a cache owned by
  `web_reader`, behind the same query ports.
- A defect in the derivation breaks the Web Reader's drawing for that book, and
  making highlights there.

## §4 crossbill-location converts, behind two ports

The `crossbill-location` library, pinned to a release tag, counts Character
Offsets and converts between xpoints and Locators. Two ports reach it, so that
only `web_reader` knows about Locators (§7):

- **`VersionedBookOpener`** (`library`) opens an EPUB once, and the
  opened book answers `offset_of`, `range_of`, `text_of` and `target_of`.
- **`ReadiumBookOpener`** (`web_reader`) opens a book that
  also answers `locator_of`, `caret_locator_of` and `place`.

A bulk caller runs off the event loop. A whole book is read at once: a spine
document that cannot be read makes the book unreadable, rather than failing
only the places inside it.

- **A Locator is placed by its quote**, or by its `progression` when it has no
  text. `cssSelector` and `fragments` are ignored. Placing grades the match
  `EXACT`, `AMBIGUOUS` or `APPROXIMATE` (§5).
- **Matching ignores whitespace.** The Web Reader sends its selection's text as
  `Range.toString()` gives it, with runs of whitespace collapsed and U+FEFF
  dropped, and does not imitate the library's newline between blocks.
- **A derived Locator** carries the rendered text with whitespace collapsed and
  one `"\n"` between blocks, a `progression` counted in characters, an `href`
  that is the container path, and a CSS selector in a narrow dialect: an id or
  `body` at the root, `tag:nth-child(n)` below it. The Web Reader writes its
  selection's selector in the same dialect, so a Locator names elements one way
  whichever side made it.
- **New xpoints use crengine's spelling** (`div`, not `div[1]`). Compare stored
  places by their offsets, never by their strings.

## §5 A Web Reader Locator must place well enough for what it claims

Placing a Locator is not trusted because it returned. Each caller accepts only
the grades its claim can bear:

| What the Web Reader sends | Accepted | Below that |
| --- | --- | --- |
| A new highlight | `EXACT` | Refused, 422 |
| A Page View's ends | `EXACT` | Refused as `not_exact`, logged |

A highlight is a claim about these words. Refusing a selection costs one
selection, on a page still showing the text, at the one moment the reader can
select again. The alternatives move the failure where the reader cannot see it:
a highlight with no xpoint exists on the web and on no e-reader, and a
low-confidence xpoint puts a guess in the canonical column that every reader of
it would have to know about.

A Page View is counted in characters, so it claims as much as a highlight does.
`APPROXIMATE`, the place a Locator with no text gets from its `progression`
alone, and `AMBIGUOUS`, a quote found in several places, are refused everywhere.

## §6 CFI is export only

EPUB CFI is never stored and never on a read path. Readium cannot consume it.
If an export is ever built, it is derived from the xpoint on request.

## §7 web_reader is its own module, and a leaf

Everything the Web Reader alone needs lives in `domain/web_reader/`,
`application/web_reader/` and `infrastructure/web_reader/`: serving
publications, resume, the Page View Push, the highlight Locator reads and the
selection write. `reading` records what both readers report and does not
know the Web Reader exists. The `web-reader-is-a-leaf` import contract in
`backend/pyproject.toml` keeps every other module from importing it.

## §8 A path-scoped publication cookie authenticates the frame

The access token lives in memory so that nothing else can reach it, and the
publication's framed documents load their images, stylesheets and fonts
themselves, through a `<base href>`, with no code of ours in the path. Those
loads can carry only a cookie.

`POST /api/v1/readium/books/{book_id}/session` is Bearer-authenticated and sets
an httpOnly cookie holding a JWT (HS256, `type: "publication"`, under
`PUBLICATION_TOKEN_SECRET_KEY` or else `SECRET_KEY`) that binds one user, one
book and an expiry.

- **Scope.** The cookie's path is `/api/v1/readium/books/{book_id}/`. The
  server also compares the token's book with the path's and answers a mismatch
  with 401. An access token must carry `type: "access"`, so a publication token
  is never spendable as one.
- **Lifetime.** The expiry is the publication TTL or what is left of the access
  token that bought it, whichever is earlier. Nothing revokes a publication
  token, so a session that ends cannot buy itself more reading on the way out.
  The response gives `expires_in` and the reader re-posts before then.
- **Read-only by construction.** The manifest, the position list and the
  resources take the cookie alone. Every write is Bearer-only and declines the
  cookie: a credential a book's own markup can make the browser spend must not
  write.
- **`SameSite=None`**, or `Lax` where `COOKIE_SECURE` is off. WebKit counts the
  framed `blob:` document cross-site and sends no `Strict` or `Lax` cookie with
  its loads. The cookie opens only GETs of one book's files, and a cross-site
  page cannot read those responses.

Rejected: **signed resource URLs**, which put the credential in logs and browser
history and would have to be minted into the shared manifest; **a cookie for the
whole API**; **a revocation list**, which buys back minutes at a lookup per
request.

## §9 A publication's scripts are disarmed

Books are uploaded from wherever their owner found them, and Readium frames each
resource as a same-origin `blob:` document with scripts allowed, so a `<script>`
in an EPUB would run with the reader's privileges.

- **The frontend sanitises every HTML resource** before Readium frames it
  (`sanitizeResponse.ts`): it removes `<script>` elements, `on*` handlers,
  `javascript:` URLs in `href` and `src`, and `<meta http-equiv="refresh">`,
  and prepends the policy `script-src blob:; object-src 'none'; child-src
  'none'`. Readium's own injected scripts arrive as `blob:` sources, and a
  book's never do.
- **The server answers every resource with `Content-Security-Policy: sandbox`**,
  so a resource loaded directly rather than framed gets an opaque origin and no
  scripts.

Rejected: dropping `allow-scripts`, which stops Readium's own injected scripts
that drive the navigator; dropping `allow-same-origin`, which stops the parent
scripting the frame at all.

**Accepted residual.** The frame is still same-origin, so anything that does get
script running there has the page. Scripted EPUB content does not work. A
separate origin for publication resources would close this; Readium's `blob:`
design makes that awkward.

## §10 Web reading is recorded as ordinary Reading Sessions

A Reading Session from the Web Reader is a `reading_sessions` row like one from
KOReader, with `device_id` `crossbill-web-reader` (`WEB_READER_DEVICE_ID`).
Statistics, progress and the Reading Session list therefore need no case for it.
The Reading Session sync requires a `device_id`, and both KOReader syncs refuse
that one: on `/reading_sessions/sync`, and as a highlight's origin device.
Nothing synced can pass for the Web Reader.

`ReadingSessionRecorder` records both readers' Reading Sessions through a Store
that never commits, and each use case commits once. Each reader places its own
Page Views first; one that cannot be placed is a Refusal, logged as
`refusing_page_view` with its reason.

The Web Reader sends its Page Views in a Push (§14), and the server
assigns each by its own time:

- **It is assigned to the reader's latest Reading Session from the Web Reader**
  of the book when shown no more than `WEB_READING_SESSION_IDLE_GAP_SECONDS` (30
  minutes) after that Reading Session's end, and extends it. Otherwise it begins
  a new Reading Session. A Push whose Page Views span a gap is split at it. A
  Push whose Page Views are all refused records no Reading Session.
- **One shown before the latest Reading Session began is `late`**, and refused.
  Only two tabs pushing out of order produce one.
- **Times are the server's.** Each Page View arrives with
  `shown_ms_before_send`, and its `shown_at` is the request's arrival minus
  that.
- **Two tabs do not race.** The Push locks the reader's Book (§14) before it
  reads the latest Reading Session, until the commit.
- **A Reading Session's Stop** is where the last Page View shown starts. In the
  Web Reader it is the last one shown in the Push that extended the Reading
  Session.
- **A Reading Session from the Web Reader is kept from its first Page View.** A
  Reading Session that can still be extended has no moment at which it is
  finished. One from KOReader is refused when its Page Views add up to less than
  `MINIMUM_READING_TIME_SECONDS`.

Rejected:

- **A Push that opens or closes a Reading Session**, a pointer to the open
  Reading Session, or a job that closes idle ones. A Page View's own time says
  which Reading Session it belongs to, whichever Push carried it.
- **Calling a Page View late against the end of the latest Page View.** Each
  Page View's `shown_at` comes from its Push's arrival, so network latency
  moves it, and two pages shown back to back can appear to overlap. Comparing
  with the Reading Session's start leaves that noise inside the Reading Session.
- **Placing Page Views in the recorder.** The two readers report different
  shapes, and each use case has already opened the book it places them in.

**Accepted costs.** Progress lags one page in the Web Reader, because a page
turn reports the page the reader left. A late Page View loses its time. A book
opened and closed at once keeps its one Page View as a Reading Session.

## §11 Page Views are measured in the frame

The Web Reader measures each settled page in the frame: the first and last text
on it, found by caret hit-testing (`caretPositionFromPoint`, or
`caretRangeFromPoint` where that is what the browser has), sent as two Locators
with quotes. They are placed at `EXACT` only (§5).

Readium's `progression` would be wrong exactly where it matters: it divides by
`scrollWidth − innerWidth`, so the last page of a resource always reports 1.0,
and the error is largest at a chapter's end, where a Chapter would cross the
Read Chapter threshold.

## §12 Reading Time is the sum of a Reading Session's Page View durations

A Reading Session's Reading Time is the sum of its Page Views' `duration_ms`,
derived on read. Every Page View counts, a page flicked past included; whether
it stayed long enough to read decides only Pages Read and Chapter Coverage.
`start_time` and `end_time` decide the day a Reading Session falls on, the order
of Reading Sessions, resume, `content_hash` and the Idle Gap.

The Web Reader's durations come from the browser, so the server bounds them:

- **A Web Reader Page View longer than the Idle Gap is refused.** KOReader
  likewise leaves out a page left showing past its own gap. A page showing that
  long is not being read.
- **Every Page View lasts at most a day**, and a Web Reader Page View was shown
  at most a day before its Push.

**Accepted costs.** A Page View that is refused takes its time with it, as does
one the offsets recompute can no longer place. A tab the system discards while
hidden never sends the Page View that was showing. A reader who stays on one
visible page longer than the Idle Gap loses that page's time.

## §13 A Reading Session links the highlights made on its Page Views

A Reading Session is linked to the highlights of its book whose start offset
lies inside one of its Page Views, as a half-open range: a highlight starting
where one Page View ends belongs to the next. Every Page View counts, however
short, because a highlight is made on the page that is showing. A deleted
highlight is linked too and hidden on read, so one that is Revived shows again.

Links are made where Page Views are stored, in the same commit, so both readers
share the rule. A highlight that reaches the server after its Reading Session's
Page Views is not linked to that Reading Session; the plugin syncs a book's
highlights before its Reading Sessions, and the Web Reader sends a Page View
only once its page has gone.

Not by time: `highlights.datetime` is device-local time without a zone, so it
cannot be placed inside a Reading Session's span.

## §14 The Web Reader stores no position, and a Book lock serializes its Pushes

The Web Reader keeps no place of its own. Every screen it shows reaches a
Reading Session as a Page View, except those before the first page turn from a
Cited Range (§16), and a Reading Session's Stop is the start of the
Page View shown last, so the latest Reading Session already says where the reader
left off (§15). Progress is answered from the same Stop (§2).

`POST /api/v1/readium/books/{book_id}/page-views` is Bearer-only (§8) and carries
Page Views alone, at least one. It answers 204 with no body, whichever of them are
refused. The Web Reader sends the Page Views that have ended once the reader has
stopped turning pages for five seconds, and when the tab is hidden; when the
reader leaves, it ends the one on screen and sends that too, with `keepalive`. A
Push that fails gives its Page Views back for the next one.

Two Pushes for one reader and Book do not each begin a Reading Session. Before
the assigner reads the latest Reading Session it locks the Book's row, scoped to
its owner, with `SELECT ... FOR NO KEY UPDATE`, and holds the lock until the
commit. It takes the lock after the EPUB is parsed and the Page Views are placed,
so parsing happens outside it. `FOR NO KEY UPDATE` conflicts with another such
lock but not with the key-share lock an insert that references the book takes,
so other writes to the book's rows do not wait. The offsets recompute takes the
same lock before it writes, so it and a Push cannot deadlock on the book's
Reading Sessions. SQLite ignores row locks, so the test suite cannot show the wait.

Rejected: **a position stored beside the Reading Sessions.** It repeats the
latest Stop, at the cost of a table, a second clock from the reader, rules for
which of two Pushes moves it, and its own offsets in the recompute.

**Accepted costs.** Each costs at most one page.

- A book reopened after a normal close opens at the first words of the page
  shown last, not at the exact place on it.
- A tab that crashes, or whose closing Push is lost, opens one page back: the
  screen on show is sent only once it goes away.
- A last page with no text, such as a cover or an image, cannot be placed, so the
  book opens at the last page with text.
- A page left on screen longer than the Idle Gap is refused (§12), so the book
  opens at the page before it.

## §15 Resume answers the Reading Position: the latest Stop from any device

`GET .../reading-position` answers the Reading Position: the Stop of the
reader's latest Reading Session of the book by `end_time`, then by id, from any
device, as a Caret Locator derived from the EPUB (§3). `source` is `web` for a
Reading Session the Web Reader recorded and `ereader` for any other, and
`recorded_at` is the Reading Session's `end_time`. A book never read answers an
empty object; a book that is not the reader's answers 404.

- **A synced Reading Session's times are normalised to UTC at the schema**,
  because they are ordered against the Web Reader's, which are the server's. A
  time sent without a UTC offset is read as UTC.
- **A Stop the book no longer holds is a fault.** Resume logs
  `resume_stop_not_placed` and answers the empty object. It does not fall back to
  an older Reading Session: a book's EPUB is never replaced, so an unplaceable
  Stop is a defect to see, not a case to work around.

## §16 A Cited Range opens by its xpoints and is not recorded until a page turn

The Web Reader opens at a Highlight, at a Chapter, at the Reading Position (§15),
or at a Cited Range: `/book/{bookId}/read?startXpoint=…&endXpoint=…`.

`GET /api/v1/readium/books/{book_id}/range-locator` derives the range's Locator
from the two xpoints. It is Bearer-only (§8), and stores nothing. `extent` says
what the Locator covers:

- **`range`**: the Locator quotes the whole range. The Web Reader opens there and
  marks the text.
- **`start`**: the range has no single Locator (§3), and this is the Caret Locator
  of its start. The Web Reader opens there, without a mark.

A start that names no place in the book answers 404. The book then opens at its
beginning, and the Web Reader says that it could not find the place.

- **The mark is a line under the text, in a decoration group of its own** that no
  observer listens to. It does not look like a Highlight, and a tap on it reaches
  the Highlight underneath, if there is one.
- **The range stays in the address**, unlike a Highlight or a Chapter, so a reload
  marks it again. The mark is there until the tab is closed.
- **No Page View is recorded before the first page turn.** Looking up a citation
  is not reading, and a Page View of it would move the Reading Position away from
  where the user left off. From the page turned to on, recording works as it does
  after any other opening. A Highlight made before it is linked to no Reading
  Session (§13), because the page it was made on has no Page View.
- **A relayout is not a page turn.** A new font size or a resized window also
  begins a Page View. The engine reports a turn only when the user did something
  that can move the page, and the chapter was not laid out again.
