# Crossbill

A self-hosted reading companion. Crossbill collects what a user marked on
their e-reader and gives them the tools to work it into understanding — in the
spirit of Mortimer J. Adler's _How to Read a Book_, whose levels of reading and
four analytical questions this domain borrows directly.

## Language

### Library

**Book**:
A book in a user's library: its EPUB file, which every book has, and its
metadata. A book arrives with its EPUB: an e-reader's first Sync uploads it, or
the user does in the browser, on the library page.
_Avoid_: title, publication, document, work

**Chapter**:
An entry in a book's table of contents. Chapters nest, so a chapter may be a
part, a section, or a leaf. In code, one line of the EPUB's own table of
contents is a _table-of-contents entry_ (`TocEntry`, `EbookTocEntry`): Chapters
are read from these lines, but a line with no title or place becomes none, and
a line that links nowhere takes the place of the first Chapter under it.
_Avoid_: section, TOC entry, heading

**Reading Stage**:
The engagement stage a user has set for a book by hand — _to read_, _skimming_,
_reading_, _finished_, _reflected_, plus _did not finish_ for a book put down
rather than completed. It is declared, never inferred from activity.
_Avoid_: status, state, progress

**Book Rating**:
What the user thinks of a Book, in stars: a half to five, in half steps. A book
has at most one, at any Reading Stage, and is _not rated_ until the user gives
it one: there is no zero. Contrast Star, a mark on a Highlight or a Chapter that
has no levels, and Flashcard Review, one rating of a flashcard.
_Avoid_: star rating, star review, review, score, grade

### Highlights

**Highlight**:
A Passage the user marked on their e-reader and imported into
Crossbill, or marked in the Web Reader. A highlight carries the passage and
where it sits in the book, plus its Highlight Note, if any, and the device it
came from. Every highlight has a Color and a Drawing Style. The words the user
writes about it in Crossbill live in a Note.
_Avoid_: annotation, clipping, excerpt, quote

**Passage**:
A stretch of a Book's text: what a Highlight marks, and what the user has
selected in the Web Reader before it becomes one. A passage marked twice is one
Highlight.
_Avoid_: excerpt, quote, selection (once it is stored), snippet

**Highlight Note**:
The words the user typed on a Highlight itself, on an e-reader or in the Web
Reader. A highlight has at most one. It travels with the highlight: a Push
carries an e-reader's edit of it, the newer edit winning, and the pull that ends
a Sync brings it back to the e-reader. It is not a Note, which the user writes
in Crossbill and links to highlights.
_Avoid_: note (bare, that is a Note), annotation (KOReader's word for the whole
highlight), KOReader note, device note, comment

**Color**:
The color a Highlight is drawn in, stored under the e-reader's name for it,
such as _yellow_. Every highlight has one: a highlight made without a color is
_gray_. Nine colors can take a Label, and a highlight can be recolored in
Crossbill to any of them: KOReader's _yellow_, _orange_, _red_, _purple_,
_blue_, _cyan_, _green_, _olive_ and _gray_. A Push stores whatever color the
e-reader sends, and a color outside the nine has no label.
_Avoid_: highlight style, device color, UI color, marker

**Drawing Style**:
How the e-reader draws a Highlight over the text, stored under the e-reader's
name for it, such as KOReader's _lighten_ or _underscore_. Every highlight has
one: a highlight made without a drawing style is _lighten_. Crossbill keeps it
so that the highlight looks the same when a Sync brings it back to the
e-reader. It plays no part in a Label.
_Avoid_: highlight style, style (bare), device style, drawer, pen

**Label**:
The meaning a user gave a Color: what they meant when they reached for the
yellow highlighter. A label is set for one book or globally. A highlight's
label is its book's label for its color, else the user's global label for that
color. So a highlight has at most one label, and recoloring it can change
its label. Contrast Tag, which the user adds to single highlights, as many as they
like.
_Avoid_: category, tag, name, highlight style

**Star**:
The user's mark on a Highlight or a Chapter they found more interesting than
average, so that it stands out. Either is _starred_ or it is not: a star has no
levels and gives no reason. It is set by hand, never inferred, and a chapter's
star says nothing of its sub-chapters or highlights. Deleting a highlight in
Crossbill takes its star away.
_Avoid_: favourite, bookmark, like, pin

### Places in a book

**xpoint**:
A place in a Book as KOReader writes it: a path to an element in one of the
EPUB's files and a count of characters into its text. It is KOReader's term.
The xpoint is the canonical position: the Character Offset and the Locator are
derived from it, and where one of them disagrees with it the xpoint is right.
KOReader recognises its own highlights by their xpoints, so Crossbill keeps
each one exactly as the e-reader sent it.
_Avoid_: xpointer, XPath, position (bare)

**Character Offset**:
The number of characters of rendered text from the start of a Book to a place
in it, derived from the xpoint. It is what puts places in order and measures
the text between them.
_Avoid_: position (bare), char index

**Locator**:
A place or a range of text in a Book in the form the Web Reader can open: the
file inside the EPUB and, where known, an element in that file and the text at
the place with the text either side of it. It is Readium's term. A Locator is
derived from the xpoint, and one the Web Reader sends is placed before anything
is stored. A Highlight whose two ends lie in different files of the EPUB has no
Locator.
_Avoid_: anchor, CFI, position (bare)

**Placement**:
Where in a Book a stretch of its text lies, as xpoints and Character Offsets: a
Highlight's Passage, a Page View's text, a Chunk. A Locator from the Web Reader
places with a confidence: exact by its quote, ambiguous when the quote
occurs several times and its context does not settle which, or approximate when
it carries no text. Only an exact placement is accepted. What cannot be placed
is not stored.
_Avoid_: resolution, anchoring, anchor, location, position (bare)

**Cited Range**:
A range of a Book's text that the Web Reader is opened at, so that the user can
look up what a Citation points to. The xpoints it starts and ends at give it.
The Web Reader marks it with a line under the text, which is no Highlight, and
records no Page View until the user turns a page. Nothing of it is stored.
_Avoid_: passage (the user marked or selected that), cited passage, excerpt,
quote

**Caret**:
A place in a Book with no extent: the point between two characters, where a
range of text would start or end. A Reading Session stops at a Caret, and a
tap in the Web Reader lands on one. A Caret lies in one file of the EPUB, so
unlike a Highlight it always has a Locator, which quotes no text.
_Avoid_: point, cursor, position (bare)

### Reading sessions and statistics

**Reading Session**:
A continuous stretch of reading that the e-reader or the Web Reader recorded —
when it started and ended, its Page Views, and its Stop. The pages can lie
anywhere in the book and in any order, so a session has no range from start to
end. An e-reader sends each session whole, in a Push. The Web Reader's
sessions are stored while they happen: each Page View it sends is _assigned_
to a session: it _extends_ the latest session if it was shown within the Idle
Gap of that session's end, and otherwise _begins_ a new one.
_Avoid_: session (bare — see AI Chat Session), sitting; join, grow, add (say
assign, extend)

**Page View**:
One appearance of a page on screen during a Reading Session: where the text on
screen starts and ends in the book, when it appeared, and how long it stayed.
Returning to a page is a new Page View. A two-page spread is one.
_Avoid_: page turn, page visit, seen page, screen

**Stop**:
The Caret where a Reading Session ended: the start of the Page View shown last.
It can lie before where the session began, because a user can turn back. It
is not the furthest place the session reached.
_Avoid_: end, end position, stopping place, last position

**Reading Position**:
Where a user left off in a book: the Stop of their latest Reading Session of it,
whichever device recorded it. The Web Reader opens a book there and stores no
place of its own. The e-reader keeps its own place and never reads this.
_Avoid_: progress (see Progress), bookmark, last page

**Progress**:
How far through a Book the user has got: where the latest Reading Session's
Stop lies, as a share of the book's text. Inferred from reading, unlike the
Reading Stage, which the user declares.
_Avoid_: completion

**Latest Reading Offset**:
The Character Offset of the latest Reading Session's Stop. Progress is measured
from it, and a Chapter that holds it is the current one.
_Avoid_: reading offset (bare), current offset, last offset

**Reading Time**:
How long a Reading Session's Page Views were on screen, summed, however briefly
each stayed. Not the span from the session's start to its end, which can include
time with no page on screen. A page left on screen longer than the Idle Gap
adds nothing: nobody was reading it.
_Avoid_: duration, session length

**Idle Gap**:
The longest pause after a Web Reader Reading Session's end that still lets a
Page View extend it; one shown later begins a new session. It is also the
longest a Web Reader Page View may stay on screen: a longer one is refused.
_Avoid_: timeout, idle time, session gap

**Chapter Coverage**:
How much of a Chapter's own text — not its sub-chapters' — the user has had
on screen long enough to read it, measured in characters and accumulated over
all their Reading Sessions on every device. Quickly flicking past a page adds
nothing to it, however often it is repeated.
_Avoid_: chapter progress

**Read Chapter**:
A Chapter whose Chapter Coverage has passed the threshold for counting as read.
Inferred from Page Views, unlike the Reading Stage, which the user declares.
A Chapter with no text of its own is never read.
_Avoid_: finished chapter, completed chapter

**Standard Page**:
1,500 characters of a Book's text: the unit Crossbill counts pages in, so that
a page is the same length on every screen and at every font size. It is no
page of any device.
_Avoid_: page (bare), screen page

**Pages Read**:
The characters a Reading Session had on screen long enough to read, each
counted once however often its page was shown, in Standard Pages. Shown with
the Standard Pages the read text lies on. The same Page
Views count towards Chapter Coverage.
_Avoid_: pages turned, start page, end page

**Activity Window**:
The 365 days the activity grid covers. It ends today, or on the day the latest
Reading Session ended when that is more than 365 days ago. Pages Read is shown
for each day in it on which a Reading Session started.
_Avoid_: range, period, span

**Streak**:
The days in a row on which the user read, counted back from today. A today
with no reading yet does not break it: the count then starts at yesterday.
_Avoid_: run, chain

**Reading Session Contribution**:
What one Reading Session adds to the statistics: when it ran, its Reading Time
and the characters it read. The statistics and the activity grid are computed
from the same contributions, so they agree on which day each one falls on.
_Avoid_: session summary, session stats

### Syncing

**Push**:
One request in which a Device sends Crossbill what it recorded. An e-reader
sends a Book's Highlights, a Book's Reading Sessions, or the Flashcard Reviews
and suspends made on it; the Web Reader sends the Page Views it showed.
What Crossbill refuses of a Push is logged, and the rest is stored.
_Avoid_: upload (that is an EPUB file), sync (the whole exchange), batch

**Sync**:
An e-reader's exchange with Crossbill for one Book: a Push of what changed on
the device, then a pull of the server's copy of the book's highlights. The
first Sync of a Book uploads its EPUB and creates the Book.
_Avoid_: upload, push (one direction of it)

**Refusal**:
Crossbill declining to store something a reader sent, for a lasting reason it
logs: a Reading Session with no Page View or too little Reading Time; a Page
View that cannot be placed, whose times cannot be right, or that no Reading
Session can take; a Highlight that cannot be placed; a Flashcard Review or
suspend for a flashcard that is gone or suspended. Of what a reader sends
together, the rest is still stored. A Duplicate is not a Refusal.
_Avoid_: drop, reject, skip

**Duplicate**:
Something a reader sent that Crossbill already holds, and so stores once: a
Highlight of text the Book already has a Highlight of, or a Reading Session
that started at the same moment from the same e-reader or the Web Reader. A
Duplicate Highlight marked again on purpose revives the stored one.
_Avoid_: skipped, repeat, copy

**Withheld**:
A Highlight the user deleted on an e-reader. Crossbill keeps it on the web,
with its notes, flashcards and Star, and sends it to no e-reader again
unless it is revived. Deleting a highlight in Crossbill removes it from the web
as well.
_Avoid_: removed from devices, not on device, hidden

**Revive**:
To bring back a Highlight that is Withheld or was deleted in Crossbill, because
the user marked the same Passage again on purpose. What a delete in Crossbill
took with it, such as flashcards and the Star, stays gone.
_Avoid_: restore, undelete, resurrect

### Chapter digests

**Skimming**:
Adler's second level of reading — systematic skimming and superficial reading —
done to find out what a book or chapter contains before reading it properly.
One of the reading stages, and the activity a Chapter Digest is meant to
support.
_Avoid_: scanning, browsing, previewing

**Chapter Digest**:
An AI-generated condensation of one chapter: a summary, its keypoints, and
comprehension questions the user can answer. Read before the chapter to support
Skimming, or after it as review — the artifact is the same either way.
Each question keeps its identity, when it was generated and when the user last
changed their answer. Regenerating a digest replaces its summary, keypoints and
unanswered questions; the questions the user has answered stay, with their
answers.
_Avoid_: prereading content, chapter summary, chapter overview

### Organizing

**Tag**:
A word or phrase the user created and added to highlights and notes. Tags are
scoped to a single book — the same word used in two books is two tags. Contrast
Label, which the user gives to a Color, not to single highlights.
_Avoid_: label, keyword, category, topic

**Tag Group**:
A named cluster of a book's tags, used to organize them.
_Avoid_: category, folder, collection

**Note**:
A piece of writing the user authored, or saved from a Note Suggestion — about a
term, a character, a concept, the gist of something, or as a reflection. A note always belongs to at least
one book, and may link to chapters, highlights and tags.
_Avoid_: annotation, comment, remark, entry

**Note Kind**:
What a Note is about, chosen by the user: _character_, _term_, _concept_,
_gist_, _reflection_ or _other_. A note with no kind reads as _other_. Gist
notes are left out when notes are counted.
_Avoid_: note type, category

**Note Suggestion**:
A note the assistant wrote at the user's request in an AI Chat Session, not yet
saved. It has a title, a body and a Note Kind, never _gist_ or _reflection_,
and may be linked to highlights in the chapter. The user saves it, changed or
as it is, which makes it a Note, linked to the chapter unless the user removes
that link, or rejects it. Contrast
Flashcard Suggestion, which holds a question and answer.
_Avoid_: draft note, proposal, generated note

**Capture**:
A Highlight or a Note, when the two are shown together on one timeline, as in
the landing page's row of the latest ones. The page itself says "highlights and
notes".
_Avoid_: entry, item, clipping

### Search

**Embedding**:
The vector Crossbill stores for one Note, Highlight, Chapter Digest or Chunk so
that their meanings can be compared. It is derived: Crossbill makes it again when
the text or the embedding model changes. The _backfill_ a user starts in the
settings embeds every Note, Highlight and Chapter Digest that has none yet. Chunks
are embedded when their Book is indexed.
_Avoid_: vector (bare), index entry

**Chunk**:
A stretch of a Book's text that Crossbill cut so that it can be found by
meaning: whole paragraphs of one Chapter and one file of the EPUB, merged to
about 200 tokens. It is derived from the EPUB and nobody chose it, unlike a
Passage, which the user marked or selected. It has a start and an end as xpoints
and Character Offsets, and its own Embedding.
_Avoid_: passage, excerpt, snippet, segment, section

**Text Index**:
All Chunks of one Book, made together with one way of cutting and one embedding
model. A Book has at most one, and is _indexed_ once it has one for the current
model. It _needs indexing_ when it has none, or when the one it has was made with
another way of cutting, rule for counting Character Offsets, or model. A Book with no
text has a Text Index with no Chunks.
_Avoid_: book index (that is a part of a printed book), search index, embeddings
(bare)

**Semantic Search**:
Search by meaning over the user's notes, highlights and chapter digests: the
query is embedded and each kind of content is ranked by how close its
Embeddings lie to it. The search page shows books matched by name above them.
_Avoid_: vector search, AI search, fuzzy search

**Own Content**:
The Highlights, Notes and Chapter Digests in a user's library, when the
assistant searches them in an AI Chat Session by their Embeddings. A Chapter
Digest is the user's own only in that it lies in their library: the assistant is
told that an AI wrote it. Each search has a _scope_: the Book the AI Chat
Session is about, a list of the user's Books, or the whole library.
_Avoid_: personal content, user data, library content, knowledge base

**Book Text Search**:
The assistant's search of the text of Books in an AI Chat Session: the Chunks
whose Embeddings lie closest to the query, however far that is. It has the same
_scope_ as a search of Own Content, and reaches only Books that are _indexed_.
_Avoid_: full-text search (that is by words), passage search, retrieval, RAG

**Related Content**:
The notes, highlights and chapter digests closest in meaning to a given one,
which is itself left out. Shown as "Related".
_Avoid_: similar, neighbours, recommendations

### Reflection and learning

**Book Reflection**:
A user's answers to Adler's four analytical-reading questions about one book:
what is it about, what does it say, do I agree, and so what. One per book. It
is a container — each answer is itself a Note — and it also gathers the term
and concept notes the user wrote while coming to terms with the author.
_Avoid_: review, summary, analysis

**Reflection Note**:
A Note serving as one of the four answers within a Book Reflection. The
reflection is the whole; a reflection note is a part.
_Avoid_: reflection (bare — that names the whole)

**Flashcard**:
A question-and-answer study card made from a highlight, a chapter, or a note,
for review by spaced repetition. Its _origin_ says whether the user wrote it
(_manual_) or Crossbill generated it and the user saved it without changes
(_generated_). The origin is fixed when the card is created.
_Avoid_: card, quiz item, cloze

**Flashcard Suggestion**:
A question and answer Crossbill generated for a highlight, a chapter or a
note, or in an AI Chat Session when the user asked for it, not yet saved. The
user saves it, which makes it a Flashcard, or rejects it. A chapter's
suggestions come in two kinds. A _term_ suggestion asks what a term the chapter
teaches means, and its answer is the definition. An _idea_ suggestion is about
the chapter's claims, mechanisms, distinctions, causes and effects. Highlight,
note and AI Chat Session suggestions have no kind. An AI Chat Session suggestion
may be linked to one highlight in the chapter, and is then saved as that
highlight's Flashcard.
_Avoid_: proposal, draft flashcard

**Flashcard Review**:
One rating of a flashcard — _again_, _hard_, _good_ or _easy_ — at the time
the user gave it. A flashcard's schedule follows from its reviews alone, in the
order they were given, whatever order they arrive in.
_Avoid_: repetition, answer, attempt, grade

**Due Flashcard**:
An active flashcard Crossbill wants reviewed now: either its scheduled review
time has passed, or it has never been reviewed (a _new_ flashcard).
_Avoid_: due card, pending card, review item

**Suspended**:
A flashcard the user has taken out of review until they unsuspend it, usually
to fix or delete it later. A suspended flashcard is never a Due Flashcard. Same
meaning as Anki's _suspend_; Anki's _bury_ (hide until tomorrow) has no
counterpart here.
_Avoid_: buried, archived, disabled

**Review**:
One pass through Due Flashcards, from opening them to the finished screen,
which shows once none is left: each rated, suspended or deleted. Each rating in
it is a Flashcard Review. Outside a reader, a Review is of one book's Due
Flashcards, opened on its flashcards page, or of every book's, opened on the
landing page.
_Avoid_: review session, study session, round, flashcard review (that is one
rating)

**Session-Start Review**:
The kind of Review that opens a Reading Session: of the book's Due
Flashcards, in any reader. Switched on per book.
_Avoid_: warm-up, recap

**AI Chat Session**:
A conversation between the user and the assistant about a chapter. Its _kind_
is a _quiz_, an open _discussion_, or a _question discussion_ about one Chapter
Digest question the user has answered.
_Avoid_: session (bare — see Reading Session), chat, thread

**Source**:
A Highlight, a Note, a Chapter Digest or a Chunk that a search found in an AI
Chat Session, and that the assistant's replies can cite. A Chunk is named by its
xpoints and shown as _book text_, so that it still opens once the Book is indexed
again. Its _source id_, such as
`s3`, names it within that AI Chat Session only and is never given to another
Source. It holds the text as the search found it. A Source that no reply cites
is removed after the reply, and gets a new source id if a search finds it again.
_Avoid_: reference, search result (once it is cited), footnote

**Citation**:
A reply's pointer to the Source a claim comes from. The assistant writes it as a
_marker_, the source id in square brackets, and the user sees a small number
that opens the Source. The numbers start from 1 in every reply. A marker that
names no Source is removed. A citation proves that the Source exists, not that it
supports the claim. Flashcard Suggestions, Note Suggestions and replies saved as
Notes hold none.
_Avoid_: reference, footnote, source link

### Background work

**Job Batch**:
A group of background jobs Crossbill runs for one request and tracks as one:
generating Chapter Digests, or making Embeddings. It counts the jobs that
completed and failed, and ends _completed_, _completed with errors_, _failed_
or _cancelled_. A user has at most one active embedding backfill.
_Avoid_: batch (bare), task, queue

### Analytics

**Analytics Consent**:
A User's permission for Crossbill to record what they do in the web app, given
in the settings once the instance has switched analytics on. It is granted or
it is not, and while granted it holds when it was granted. Nothing of a User's
is recorded without it, and withdrawing it deletes what was recorded.
_Avoid_: opt-in, tracking consent, analytics setting

**Analytics Event**:
One thing a User did in the web app that is worth counting, stored with the
time Crossbill received it, the form factor (_phone_, _tablet_ or _desktop_),
the viewport size (the window's size in CSS pixels), the browser's
`User-Agent`, and the Book and Chapter it concerns, if any. Crossbill stores
one only while the instance has analytics on and the User's Analytics Consent
is granted. A deleted Book's events stay, naming no Book. A _page viewed_ event
names a page of the web app by its route template; it is not a Page View,
which is a page of a Book.
_Avoid_: tracking event, metric, hit, log entry

### People and devices

**User**:
A person with an account on this Crossbill instance. Crossbill is multi-user and
every book, highlight and note belongs to exactly one of them.
_Avoid_: reader (that is a Device: an e-reader or the Web Reader), account,
owner, member

**E-reader**:
The user's reading device, running the KOReader plugin. Most highlights and
reading sessions come from it — the Web Reader makes the rest. Its names for
colors and drawing styles are the ones a highlight stores. Besides a Sync, it
can pull chapter digests down for reading on the device.
When two e-readers edit the same highlight, the newer edit wins.
_Avoid_: client, device (that is any reader, see Device), KOReader (when
speaking of the role rather than the software)

**E-reader Book ID**:
The id an e-reader names a Book by, since it does not know Crossbill's own.
The KOReader plugin computes it from the book's title and authors, so an EPUB
uploaded in the browser gets the same one. Every Push and pull of an e-reader
finds the Book by it, and a User has at most one Book with a given E-reader
Book ID.
_Avoid_: client book id, client id

**Device**:
Whichever reader sent something: an e-reader, told apart from the others by
its own id, or the Web Reader. A Highlight records the device it was made on,
and a Reading Session the device that recorded it.
_Avoid_: client

**Web Reader**:
The reader built into Crossbill that shows a book's EPUB in the browser. Like
the e-reader, it records reading sessions and makes highlights, which reach the
e-reader on its next Sync. Internally, the EPUB as the Web Reader serves it is a
_publication_ — Readium's term; say Book everywhere else.
_Avoid_: e-reader, viewer, browser reader
