import type { ChapterFlashcardSuggestions } from '@/api/generated/model';
import { aBookDetails, aChapter, aFlashcard } from '@tests/fixtures/book';
import { aChapterDigest, aDigestQuestion } from '@tests/fixtures/digest';
import { aNote } from '@tests/fixtures/notes';
import { aDigestMatch, aHighlightMatch, aNoteMatch } from '@tests/fixtures/search';
import {
  expectQuestionEditedInTab,
  expectSuggestionAccepted,
  expectSuggestionSavedFromDialog,
  openFlashcardsTab,
  saveFlashcardDialog,
  suggestFlashcards,
} from '@tests/harness/flashcardDialog';
import { renderApp } from '@tests/harness/renderApp';
import { afterFrames, afterTheAnswersRender } from '@tests/harness/settle';
import { atCompactViewport } from '@tests/harness/viewport';
import { settingsWithAi, settingsWithEmbeddings } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { globalSearchApi, relatedContentApi } from '@tests/msw/searchApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse, type RequestHandler } from 'msw';
import { expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

const SEARCH_PLACEHOLDER = 'Search chapters by meaning...';

const A_DIGEST_QUESTION = 'What makes attention a filter?';

/** Two parts, one leaf chapter each — enough to prove ancestors survive. */
const aStructuredBook = () =>
  aBookDetails({
    chapters: [
      aChapter({ id: 10, name: 'Part One', chapter_number: 1 }),
      aChapter({ id: 11, name: 'Attention and memory', chapter_number: 2, parent_id: 10 }),
      aChapter({ id: 20, name: 'Part Two', chapter_number: 3 }),
      aChapter({ id: 21, name: 'Roman roads', chapter_number: 4, parent_id: 20 }),
    ],
  });

/**
 * The structure tab of a book where "attention" matches chapter 11 only,
 * rendered and settled — "Roman roads" on screen is the unfiltered tree.
 */
const renderStructureWithAttentionMatch = async () => {
  worker.use(
    settingsWithEmbeddings(true),
    ...globalSearchApi({
      attention: {
        digests: [
          aDigestMatch({ chapter_id: 11, chapter_name: 'Attention and memory', score: 0.72 }),
        ],
      },
    }),
    ...bookApi({ book: aStructuredBook() }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });
  await expect.element(screen.getByText('Roman roads')).toBeVisible();
  return screen;
};

test('searching narrows the chapter tree to matches and their parents', async () => {
  const screen = await renderStructureWithAttentionMatch();

  // The field searches on Enter, not per keystroke.
  await userEvent.fill(screen.getByPlaceholder(SEARCH_PLACEHOLDER), 'attention');
  await userEvent.keyboard('{Enter}');

  // The non-matching branch disappearing is what proves the search landed.
  await expect.element(screen.getByText('Roman roads')).not.toBeInTheDocument();
  await expect.element(screen.getByText('Attention and memory')).toBeVisible();
  await expect.element(screen.getByText('Part One')).toBeVisible();
  expect(screen.getByText('Part Two').elements()).toHaveLength(0);

  // Clearing restores the whole tree.
  await userEvent.fill(screen.getByPlaceholder(SEARCH_PLACEHOLDER), '');
  await userEvent.keyboard('{Enter}');
  await expect.element(screen.getByText('Roman roads')).toBeVisible();
  await expect.element(screen.getByText('Part Two')).toBeVisible();
});

test('leaving the search field runs the search without pressing Enter', async () => {
  const screen = await renderStructureWithAttentionMatch();

  await userEvent.fill(screen.getByPlaceholder(SEARCH_PLACEHOLDER), 'attention');
  await userEvent.tab();

  await expect.element(screen.getByText('Roman roads')).not.toBeInTheDocument();
  await expect.element(screen.getByText('Attention and memory')).toBeVisible();
});

/**
 * Three levels deep, with a Latest Reading Offset that makes "Part Two" the true
 * current chapter (read, and its next top-level sibling "Part Three" is not).
 * "Deep Topic" sits two levels under "Part One" (10 > 11 > 12), so a search
 * that matches only it must still expand both ancestors to reveal it.
 */
const aBookWithLatestReadingOffset = () =>
  aBookDetails({
    latest_reading_offset: 5000,
    chapters: [
      aChapter({
        id: 10,
        name: 'Part One',
        chapter_number: 1,
        start_offset: 0,
        read_state: 'read',
      }),
      aChapter({
        id: 11,
        name: 'Overview',
        chapter_number: 2,
        parent_id: 10,
        start_offset: 1000,
      }),
      aChapter({
        id: 12,
        name: 'Deep Topic',
        chapter_number: 3,
        parent_id: 11,
        start_offset: 2000,
      }),
      aChapter({
        id: 20,
        name: 'Part Two',
        chapter_number: 4,
        start_offset: 5000,
      }),
      aChapter({
        id: 21,
        name: 'Section X',
        chapter_number: 5,
        parent_id: 20,
        start_offset: 6000,
      }),
      aChapter({
        id: 30,
        name: 'Part Three',
        chapter_number: 6,
        start_offset: 10000,
      }),
    ],
  });

test('a search reveals a deeply-nested match and leaves the current-chapter indicator on the true current chapter', async () => {
  worker.use(
    settingsWithEmbeddings(true),
    ...globalSearchApi({
      deep: {
        digests: [
          aDigestMatch({ chapter_id: 12, chapter_name: 'Deep Topic', score: 0.5 }),
          // Scored above "Deep Topic" so the top level re-sorts to [Part Two,
          // Part One] — the opposite of document order, which is what would
          // fool an index-based "next sibling" current-chapter check.
          aDigestMatch({ chapter_id: 20, chapter_name: 'Part Two', score: 0.9 }),
        ],
      },
    }),
    ...bookApi({ book: aBookWithLatestReadingOffset() }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });
  await expect.element(screen.getByText('Part Three')).toBeVisible();

  await userEvent.fill(screen.getByPlaceholder(SEARCH_PLACEHOLDER), 'deep');
  await userEvent.keyboard('{Enter}');

  // The non-matching top-level chapter disappearing is what proves the
  // search landed before the assertions below are trusted.
  await expect.element(screen.getByText('Part Three')).not.toBeInTheDocument();

  // Finding 2: a match two levels down (10 > 11 > 12) stays reachable —
  // both ancestor accordions must have expanded, not just the top one.
  await expect.element(screen.getByText('Deep Topic')).toBeVisible();

  // Finding 1: "Part Two" is current in document order regardless of how
  // the search re-sorts the top level; "Part One" is merely read.
  await expect
    .element(screen.getByRole('img', { name: 'Part Two: Current chapter' }))
    .toBeVisible();
  await expect.element(screen.getByRole('img', { name: 'Part One: Read chapter' })).toBeVisible();
  expect(screen.getByRole('img', { name: 'Part One: Current chapter' }).elements()).toHaveLength(0);
});

test('read marks come from the server, and the current chapter outranks them', async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        latest_reading_offset: 5400,
        chapters: [
          aChapter({ id: 1, name: 'Opening', start_offset: 0, read_state: 'read' }),
          aChapter({ id: 2, name: 'Jumped over', start_offset: 1000, read_state: 'not_read' }),
          aChapter({ id: 3, name: 'Plate', start_offset: 2000, read_state: 'unmeasurable' }),
          aChapter({ id: 4, name: 'Revisited', start_offset: 5000, read_state: 'read' }),
          aChapter({
            id: 41,
            name: 'Frontispiece',
            parent_id: 4,
            start_offset: 5000,
            read_state: 'unmeasurable',
          }),
          aChapter({ id: 5, name: 'Read before', start_offset: 9000, read_state: 'read' }),
        ],
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });

  await expect.element(screen.getByRole('img', { name: 'Opening: Read chapter' })).toBeVisible();
  await expect
    .element(screen.getByRole('img', { name: 'Jumped over: Unread chapter' }))
    .toBeVisible();
  await expect
    .element(screen.getByRole('img', { name: 'Revisited: Current chapter' }))
    .toBeVisible();
  await expect
    .element(screen.getByRole('img', { name: 'Frontispiece: Current chapter' }))
    .toBeVisible();
  await expect
    .element(screen.getByRole('img', { name: 'Read before: Read chapter' }))
    .toBeVisible();
  await expect.element(screen.getByText('Plate')).toBeVisible();
  expect(screen.getByRole('img', { name: /^Plate:/ }).elements()).toHaveLength(0);
});

/**
 * A parent row has two jobs, so it splits: the title opens the chapter, the
 * chevron (and the rest of the row) works the children list. Each must leave
 * the other alone.
 */
test('a parent chapter opens from its title, and expands from its chevron', async () => {
  worker.use(...bookApi({ book: aStructuredBook() }).handlers);

  const screen = await renderApp({ path: '/book/1/structure' });
  await expect.element(screen.getByText('Part One')).toBeVisible();

  await userEvent.click(screen.getByRole('button', { name: 'Collapse Part One' }));
  await expect.element(screen.getByText('Attention and memory')).not.toBeInTheDocument();
  expect(screen.getByRole('dialog').elements()).toHaveLength(0);

  await userEvent.click(screen.getByRole('button', { name: 'Expand Part One' }));
  await expect.element(screen.getByText('Attention and memory')).toBeVisible();

  await userEvent.click(screen.getByText('Part One'));

  await expect
    .element(screen.getByRole('dialog').getByRole('tab', { name: 'Questions' }))
    .toBeVisible();
  // The title must not double as a toggle: the branch stays open behind it.
  await expect.element(screen.getByText('Attention and memory')).toBeInTheDocument();
});

/**
 * The case a related-content link hits: parents are digested and embedded like
 * any other chapter, so a semantic result can address one directly. While the
 * dialog resolved against leaves only, that URL rendered nothing at all — no
 * dialog, no error, the search param simply unread.
 */
test('a link straight to a parent chapter opens its dialog', async () => {
  worker.use(...bookApi({ book: aStructuredBook() }).handlers);

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });

  await expect
    .element(screen.getByRole('dialog').getByRole('tab', { name: 'Questions' }))
    .toBeVisible();
});

/** The related content of a chapter whose dialog is open, answered with `matches`. */
const openRelatedStrip = async (matches: Parameters<typeof relatedContentApi>[0]) => {
  worker.use(
    settingsWithEmbeddings(true),
    ...relatedContentApi(matches),
    ...bookApi({ book: aStructuredBook(), digests: [aChapterDigest({ chapter_id: 10 })] }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });

  const strip = screen.getByRole('group', { name: 'Related' });
  await expect.element(strip).toBeVisible();
  return strip;
};

/**
 * One strip for the whole chapter, not one per tab.
 *
 * Cosine similarity is a single scale across the three content types, so the
 * best matches for a chapter are simply the best matches; the scores here are
 * deliberately interleaved across types, which three per-type strips could not
 * show. The body also carries a score the old client-side floor would have
 * dropped — the floor is the endpoint's now, and nothing filters here.
 */
test('related content renders as one ranking across every content type', async () => {
  const strip = await openRelatedStrip({
    highlights: [aHighlightMatch({ score: 0.71, text: 'A related highlight' })],
    notes: [aNoteMatch({ score: 0.83, title: 'A related note' })],
    digests: [aDigestMatch({ score: 0.5, chapter_id: 11, summary: 'A related chapter' })],
  });

  const cards = strip.getByRole('listitem').elements();
  expect(cards.map((card) => card.textContent)).toEqual([
    expect.stringContaining('A related note'),
    expect.stringContaining('A related highlight'),
    expect.stringContaining('A related chapter'),
  ]);
});

test('related cards line their book info up however short the text is', async () => {
  const strip = await openRelatedStrip({
    highlights: [
      aHighlightMatch({ id: 301, book_title: 'Long', text: 'A long passage. '.repeat(30) }),
      aHighlightMatch({ id: 302, book_title: 'Short', text: 'A short passage.' }),
    ],
  });
  const bottomOf = (book: string) =>
    strip.getByText(book, { exact: false }).element().getBoundingClientRect().bottom;
  expect(bottomOf('Short ·')).toBeCloseTo(bottomOf('Long ·'), 0);
});

/**
 * A chapter dialog lives in a search param, and closes itself with
 * `history.back()`. The router renders that popstate like any other
 * navigation, which means scrolling to the top of the page unless it is
 * restoring the position the entry was left at (`scrollRestoration`) — so the
 * page under a dismissed dialog used to jump back to the first chapter.
 */
test('closing a chapter dialog leaves the page where it was scrolled to', async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        chapters: Array.from({ length: 40 }, (_, index) =>
          aChapter({ id: 100 + index, name: `Chapter ${index + 1}`, chapter_number: index + 1 })
        ),
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });
  await expect.element(screen.getByText('Chapter 40')).toBeVisible();

  window.scrollTo(0, 600);
  expect(window.scrollY).toBe(600);

  await userEvent.click(screen.getByText('Chapter 10'));
  await expect
    .element(screen.getByRole('dialog').getByRole('tab', { name: 'Questions' }))
    .toBeVisible();

  // Where the dialog's body-scroll lock parked the page, read rather than
  // assumed to be 600: driving a real click scrolls its target into view
  // first, which can move the page a little.
  const parked = -Number.parseFloat(document.body.style.top);
  expect(parked).toBeGreaterThan(0);

  await userEvent.click(screen.getByRole('button', { name: 'Close dialog' }));
  await expect.element(screen.getByRole('dialog')).not.toBeInTheDocument();

  // Settled rather than polled: the regression restored the position and then
  // scrolled away from it a frame later, which a poll would call a pass.
  await afterFrames(3);
  expect(window.scrollY).toBe(parked);
});

/** The structure tab, where "Attention and memory" has one unanswered digest question. */
const renderStructureWithOneOpenQuestion = () => {
  worker.use(
    settingsWithAi(true),
    ...bookApi({
      book: aStructuredBook(),
      digests: [
        aChapterDigest({
          chapter_id: 11,
          questions: [aDigestQuestion({ question: A_DIGEST_QUESTION })],
        }),
      ],
    }).handlers
  );
  return renderApp({ path: '/book/1/structure' });
};

/**
 * A digest answer saves itself when the field is left, with nothing else on
 * screen to say so — the reader had no way to know their answer was stored.
 */
test('a digest answer says it saved when the field is left', async () => {
  const screen = await renderStructureWithOneOpenQuestion();
  await userEvent.click(screen.getByText('Attention and memory'));

  const dialog = screen.getByRole('dialog');
  const answer = dialog.getByPlaceholder('Write your answer...');
  await expect.element(answer).toBeVisible();
  expect(dialog.getByText('Saved').elements()).toHaveLength(0);

  // The marker's space is reserved, so appearing must not push what is under
  // it. Measured as the gap between the field and the bottom of its tab panel
  // rather than an absolute position, which the dialog's own scrolling would move.
  const gapBelowField = () =>
    dialog.getByRole('tabpanel').element().getBoundingClientRect().bottom -
    answer.element().getBoundingClientRect().bottom;
  const restingGap = gapBelowField();

  await userEvent.fill(answer, 'It drops what is not attended to.');
  await userEvent.click(dialog.getByText(A_DIGEST_QUESTION));

  await expect.element(dialog.getByText('Saved')).toBeVisible();
  expect(gapBelowField()).toBe(restingGap);

  // And it clears itself again — the marker fades out rather than sticking.
  await expect.element(dialog.getByText('Saved')).not.toBeInTheDocument();
  expect(gapBelowField()).toBe(restingGap);
});

test('a chapter row counts its notes, like the dialog it opens', async () => {
  worker.use(
    ...bookApi({
      book: aStructuredBook(),
      notes: [
        aNote({ id: 100, title: 'Attention as a filter', chapter_ids: [11] }),
        aNote({ id: 101, title: 'Spotlight metaphor', chapter_ids: [11] }),
        aNote({ id: 102, title: 'Unlinked', chapter_ids: [] }),
      ],
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });
  await expect.element(screen.getByText('Attention and memory')).toBeVisible();

  await expect.element(screen.getByRole('img', { name: '2 notes' })).toBeVisible();
  // The note linked to no chapter is counted against none of them.
  expect(screen.getByRole('img', { name: '3 notes' }).elements()).toHaveLength(0);
  expect(screen.getByRole('img', { name: '1 note' }).elements()).toHaveLength(0);
});

test('only a chapter whose digest questions are all answered is marked on its row', async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        chapters: [
          aChapter({ id: 1, name: 'Undigested' }),
          aChapter({ id: 2, name: 'Nothing to ask' }),
          aChapter({ id: 3, name: 'Half answered' }),
          aChapter({ id: 4, name: 'All answered' }),
        ],
      }),
      digests: [
        aChapterDigest({ id: 502, chapter_id: 2, questions: [] }),
        aChapterDigest({
          id: 503,
          chapter_id: 3,
          // Whitespace is no answer: it counts against the chapter.
          questions: [
            aDigestQuestion({ user_answer: 'A filter.' }),
            aDigestQuestion({ user_answer: '  ' }),
          ],
        }),
        aChapterDigest({
          id: 504,
          chapter_id: 4,
          questions: [aDigestQuestion({ user_answer: 'A filter.' })],
        }),
      ],
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });

  // The one mark proves the digests rendered, so the absences below are real.
  await expect
    .element(screen.getByRole('img', { name: /^All answered: All questions answered/ }))
    .toBeVisible();
  expect(screen.getByRole('img', { name: /: All questions answered$/ }).elements()).toHaveLength(1);
});

test("answering a chapter's last unanswered question marks its row answered", async () => {
  const screen = await renderStructureWithOneOpenQuestion();
  const answeredMark = screen.getByRole('img', {
    name: 'Attention and memory: All questions answered',
  });

  // Enabled once the digests have loaded, so the row has had its chance.
  await expect.element(screen.getByRole('button', { name: 'More digest actions' })).toBeEnabled();
  expect(answeredMark.elements()).toHaveLength(0);

  await userEvent.click(screen.getByText('Attention and memory'));
  const dialog = screen.getByRole('dialog');
  await userEvent.fill(dialog.getByPlaceholder('Write your answer...'), 'A filter.');
  await userEvent.click(dialog.getByText(A_DIGEST_QUESTION));
  await expect.element(dialog.getByText('Saved')).toBeVisible();
  await userEvent.click(screen.getByRole('button', { name: 'Close dialog' }));

  await expect.element(answeredMark).toBeVisible();
});

test('the chapter dialog offers a copy-link, with or without AI', async () => {
  worker.use(settingsWithAi(false), ...bookApi({ book: aStructuredBook() }).handlers);

  const screen = await renderApp({ path: '/book/1/structure?chapterId=11' });
  const dialog = screen.getByRole('dialog');

  await expect.element(dialog.getByRole('button', { name: 'Copy link to chapter' })).toBeVisible();
  // The generate button is the AI feature, not the toolbar it sits in.
  expect(dialog.getByRole('button', { name: /Generate digest/ }).elements()).toHaveLength(0);
});

test('starring a part from its dialog marks its row alone, and unstarring clears it', async () => {
  worker.use(...bookApi({ book: aStructuredBook() }).handlers);
  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  const dialog = screen.getByRole('dialog');
  const starredRows = screen.getByRole('button', { name: /Starred/, includeHidden: true });

  await userEvent.click(dialog.getByRole('button', { name: 'Star', exact: true }));

  await expect.element(dialog.getByRole('button', { name: 'Unstar' })).toBeEnabled();
  await expect.element(starredRows).toMatchTextContent('Part One');

  await userEvent.click(dialog.getByRole('button', { name: 'Unstar' }));

  await expect.element(dialog.getByRole('button', { name: 'Star', exact: true })).toBeEnabled();
  expect(starredRows.elements()).toHaveLength(0);
});

test('the chapter dialog offers the reader, opened at the chapter', async () => {
  worker.use(...bookApi({ book: aStructuredBook() }).handlers);

  const screen = await renderApp({ path: '/book/1/structure?chapterId=11' });

  await expect
    .element(screen.getByRole('dialog').getByRole('link', { name: 'Open chapter in reader' }))
    .toHaveAttribute('href', '/book/1/read?chapterId=11');
});

/**
 * The tab used to return its empty message *instead of* the header, so a book
 * with no chapter structure lost its title, its search field and the digest
 * toolbar all at once.
 */
test('a book with no chapters keeps the structure header', async () => {
  worker.use(...bookApi({ book: aBookDetails({ chapters: [] }) }).handlers);

  const screen = await renderApp({ path: '/book/1/structure' });

  await expect.element(screen.getByRole('main').getByRole('status')).toBeVisible();
  await expect.element(screen.getByRole('heading', { name: 'Structure' })).toBeVisible();
});

test('the structure toolbar confirms and requests regenerating every digest', async () => {
  const book = aBookDetails({
    chapters: [
      aChapter({ id: 10, name: 'Existing', start_offset: 0 }),
      aChapter({ id: 20, name: 'Missing', start_offset: 1000 }),
    ],
  });
  let regenerateExisting: string | null | undefined;

  worker.use(
    settingsWithAi(true),
    ...bookApi({
      book,
      digests: [
        aChapterDigest({
          chapter_id: 10,
          questions: [aDigestQuestion({ user_answer: 'My saved answer' })],
        }),
      ],
    }).handlers,
    http.post('/api/v1/jobs/books/:bookId/digests', ({ request }) => {
      regenerateExisting = new URL(request.url).searchParams.get('regenerate_existing');
      return HttpResponse.json(
        {
          id: 70,
          batch_type: 'chapter_digest',
          reference_id: '1',
          total_jobs: 2,
          completed_jobs: 0,
          failed_jobs: 0,
          status: 'pending',
          created_at: '2026-01-01T00:00:00Z',
          updated_at: '2026-01-01T00:00:00Z',
        },
        { status: 202 }
      );
    }),
    http.get('/api/v1/jobs/batches/:batchId', () =>
      HttpResponse.json({
        id: 70,
        batch_type: 'chapter_digest',
        reference_id: '1',
        total_jobs: 2,
        completed_jobs: 2,
        failed_jobs: 0,
        status: 'completed',
        created_at: '2026-01-01T00:00:00Z',
        updated_at: '2026-01-01T00:01:00Z',
      })
    )
  );

  const screen = await renderApp({ path: '/book/1/structure' });
  const generateMissing = screen.getByRole('button', { name: 'Generate missing digests' });
  const moreActions = screen.getByRole('button', { name: 'More digest actions' });
  await expect.element(generateMissing).toBeEnabled();
  await expect.element(moreActions).toBeEnabled();

  await userEvent.click(moreActions);
  await userEvent.click(screen.getByRole('menuitem', { name: 'Regenerate all digests' }));

  const confirmation = screen.getByRole('alertdialog');
  await expect
    .element(confirmation.getByText(/replace 1 existing.*generate 1 missing/i))
    .toBeVisible();
  await expect
    .element(confirmation.getByText(/summaries and key points will be replaced/i))
    .toBeVisible();
  expect(regenerateExisting).toBeUndefined();

  await userEvent.click(confirmation.getByRole('button', { name: 'Regenerate all' }));
  await expect.poll(() => regenerateExisting).toBe('true');
});

test('digest actions are disabled when they have nothing to do', async () => {
  worker.use(
    settingsWithAi(true),
    ...bookApi({
      book: aBookDetails({
        chapters: [aChapter({ id: 10, start_offset: 0 })],
      }),
      digests: [aChapterDigest({ chapter_id: 10 })],
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });
  await expect
    .element(screen.getByRole('button', { name: 'Generate missing digests' }))
    .toBeDisabled();
  await expect.element(screen.getByRole('button', { name: 'More digest actions' })).toBeEnabled();
});

test('regenerate is unavailable before the book has a digest', async () => {
  worker.use(
    settingsWithAi(true),
    ...bookApi({
      book: aBookDetails({
        chapters: [aChapter({ id: 10, start_offset: 0 })],
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure' });
  await expect
    .element(screen.getByRole('button', { name: 'Generate missing digests' }))
    .toBeEnabled();
  await expect.element(screen.getByRole('button', { name: 'More digest actions' })).toBeDisabled();
});

test('regenerating one chapter warns before replacing its questions and answers', async () => {
  let requested = false;
  const digest = aChapterDigest({
    chapter_id: 11,
    questions: [aDigestQuestion({ user_answer: 'My saved answer' })],
  });
  worker.use(
    settingsWithAi(true),
    ...bookApi({ book: aStructuredBook(), digests: [digest] }).handlers,
    http.post('/api/v1/chapters/:chapterId/digest/generate', () => {
      requested = true;
      return HttpResponse.json(digest);
    })
  );

  const screen = await renderApp({ path: '/book/1/structure?chapterId=11' });
  await userEvent.click(
    screen.getByRole('dialog').getByRole('button', { name: 'Regenerate digest' })
  );

  const confirmation = screen.getByRole('alertdialog');
  await expect.element(confirmation.getByText(/summary and key points/i)).toBeVisible();
  expect(requested).toBe(false);

  await userEvent.click(confirmation.getByRole('button', { name: 'Regenerate' }));
  await expect.poll(() => requested).toBe(true);
});

/**
 * The chapter dialog is the one place in the app where a `CommonDialog` pages
 * between entities, tabs its content and opens a second dialog on top of
 * itself at once, so the shell's own contracts are asserted through it rather
 * than through a stub dialog with `vi.fn()` arrows.
 */
const openChapterDialog = async (handlers: RequestHandler[]) => {
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  const dialog = screen.getByRole('dialog');
  await expect.element(dialog.getByRole('tab', { name: 'Questions' })).toBeVisible();

  return { screen, dialog };
};

const openFirstChapterDialog = () =>
  openChapterDialog([settingsWithAi(true), ...bookApi({ book: aStructuredBook() }).handlers]);

test('a chapter dialog still opens when its related content fails to load', async () => {
  const { dialog } = await openChapterDialog([
    settingsWithEmbeddings(true),
    http.get('/api/v1/semantic/related', () => new HttpResponse(null, { status: 500 })),
    ...bookApi({ book: aStructuredBook(), digests: [aChapterDigest({ chapter_id: 10 })] }).handlers,
  ]);

  await expect.element(dialog.getByRole('alert')).not.toBeInTheDocument();
  await expect.element(dialog.getByRole('group', { name: 'Related' })).not.toBeInTheDocument();
});

/**
 * One pair of arrows, in the footer, at every width. There was briefly a
 * second pair flanking the content from `sm` up, so a tablet carried four
 * arrow buttons for two actions.
 */
test('the chapter dialog pages from a single pair of footer arrows at any width', async () => {
  const { dialog } = await openFirstChapterDialog();

  const onePairOnly = async () => {
    expect(dialog.getByRole('button', { name: 'Next' }).elements()).toHaveLength(1);
    expect(dialog.getByRole('button', { name: 'Previous' }).elements()).toHaveLength(1);
    // Nothing precedes the first chapter, so its arrow retires rather than
    // disappearing — the pair must not reflow as the reader pages.
    await expect.element(dialog.getByRole('button', { name: 'Previous' })).toBeDisabled();
  };

  await onePairOnly();
  await atCompactViewport(onePairOnly);

  await userEvent.click(dialog.getByRole('button', { name: 'Next' }));

  await expect.element(dialog.getByText('Attention and memory')).toBeVisible();
  await expect.element(dialog.getByRole('button', { name: 'Previous' })).toBeEnabled();
});

test('arrow keys page the chapter dialog and stop at the ends of the book', async () => {
  const { dialog } = await openFirstChapterDialog();

  // Nothing before the first chapter: the key is inert rather than wrapping.
  await userEvent.keyboard('{ArrowLeft}');
  await expect.element(dialog.getByText('Part One')).toBeVisible();

  await userEvent.keyboard('{ArrowRight}');
  await expect.element(dialog.getByText('Attention and memory')).toBeVisible();
});

/**
 * Regressions for #620 and #621. Registration on the dialog stack lives in the
 * shell, so a second dialog shadows the one beneath it without its own author
 * opting in; and its scroll lock unwinding on close must leave the outer
 * dialog's lock — and the page position parked under it — untouched.
 */
test('a dialog stacked on the chapter dialog shadows it, and closing it restores paging', async () => {
  worker.use(
    http.post('/api/v1/chapters/:chapterId/quiz-sessions', () =>
      HttpResponse.json({ ai_chat_session_id: 1, message: 'Name one thing attention filters out.' })
    )
  );
  const { screen, dialog } = await openFirstChapterDialog();

  expect(document.body.style.position).toBe('fixed');
  const lockedTop = document.body.style.top;

  await userEvent.click(dialog.getByRole('button', { name: 'Quiz me' }));
  const quiz = screen.getByRole('dialog').last();
  await expect.element(quiz.getByText('Quiz: Part One')).toBeVisible();

  // The quiz pages between nothing, so it renders no footer at all.
  expect(quiz.getByRole('button', { name: 'Next' }).elements()).toHaveLength(0);
  expect(quiz.getByRole('button', { name: 'Previous' }).elements()).toHaveLength(0);

  await userEvent.keyboard('{ArrowRight}');
  await expect.element(dialog.first().getByText('Part One')).toBeVisible();

  await userEvent.click(quiz.getByRole('button', { name: 'Close dialog' }));
  await expect.element(screen.getByText('Quiz: Part One')).not.toBeInTheDocument();

  expect(document.body.style.position).toBe('fixed');
  expect(document.body.style.top).toBe(lockedTop);

  await userEvent.keyboard('{ArrowRight}');
  await expect.element(dialog.getByText('Attention and memory')).toBeVisible();
});

/**
 * Start requests of a chapter's AI Chat Sessions of one kind. The nth start
 * opens with `Opening n`; with `failsFirst`, the first start fails instead.
 */
const chapterAIChatSessionStarts = (kind: 'quiz' | 'discussion', { failsFirst = false } = {}) => {
  const starts = { count: 0 };
  worker.use(
    http.post(`/api/v1/chapters/:chapterId/${kind}-sessions`, () => {
      starts.count += 1;
      if (failsFirst && starts.count === 1) return new HttpResponse(null, { status: 500 });
      return HttpResponse.json(
        { ai_chat_session_id: starts.count, message: `Opening ${starts.count}` },
        { status: 201 }
      );
    })
  );
  return starts;
};

test.each([
  ['quiz', 'Quiz me'],
  ['discussion', 'Discuss the chapter'],
] as const)('each open of a %s starts one AI Chat Session', async (kind, button) => {
  const starts = chapterAIChatSessionStarts(kind);
  const { screen, dialog } = await openFirstChapterDialog();

  await userEvent.click(dialog.getByRole('button', { name: button }));
  const chat = screen.getByRole('dialog').last();
  await expect.element(chat.getByText(/^Opening \d/)).toBeVisible();
  await afterTheAnswersRender(screen.queryClient);
  expect(starts.count).toBe(1);

  await userEvent.click(chat.getByRole('button', { name: 'Close dialog' }));
  await expect.element(screen.getByText('Opening 1')).not.toBeInTheDocument();
  await userEvent.click(dialog.getByRole('button', { name: button }));

  await expect.element(chat.getByText('Opening 2')).toBeVisible();
  await afterTheAnswersRender(screen.queryClient);
  expect(starts.count).toBe(2);
});

test('an AI Chat Session that failed to start starts once more on retry', async () => {
  const starts = chapterAIChatSessionStarts('quiz', { failsFirst: true });
  const { screen, dialog } = await openFirstChapterDialog();

  await userEvent.click(dialog.getByRole('button', { name: 'Quiz me' }));
  const quiz = screen.getByRole('dialog').last();
  await expect.element(quiz.getByRole('alert')).toBeVisible();

  await userEvent.click(quiz.getByRole('button', { name: 'Try again' }));

  await expect.element(quiz.getByText('Opening 2')).toBeVisible();
  await afterTheAnswersRender(screen.queryClient);
  expect(starts.count).toBe(2);
  expect(quiz.getByRole('alert').elements()).toHaveLength(0);
});

/**
 * The tab strip claims the arrow keys while it holds focus; without that the
 * enclosing dialog steals them and walking the tabs pages the chapter away.
 */
test('arrow keys inside the tab strip move between tabs rather than paging the chapter', async () => {
  const { dialog } = await openFirstChapterDialog();

  await userEvent.click(dialog.getByRole('tab', { name: 'Questions' }));
  await userEvent.keyboard('{ArrowRight}');

  const notesTab = dialog.getByRole('tab', { name: 'Notes' });
  await expect.element(notesTab).toHaveFocus();
  await expect.element(dialog.getByText('Part One')).toBeVisible();

  await userEvent.keyboard('{Enter}');

  const panel = dialog.getByRole('tabpanel');
  await expect.element(panel).toHaveAccessibleName('Notes');
  await expect.element(notesTab).toHaveAttribute('aria-controls', panel.element().id);
});

test("a flashcard made from a chapter's dialog lists under that chapter", async () => {
  const api = bookApi({
    book: aBookDetails({ chapters: [aChapter({ id: 10, name: 'On Attention' })] }),
  });
  worker.use(...api.handlers);

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  const flashcards = await openFlashcardsTab(screen);
  await userEvent.click(flashcards.getByRole('button', { name: 'New flashcard' }));
  await saveFlashcardDialog(screen, 'New flashcard', {
    question: 'What is attention?',
    answer: 'A filter.',
  });

  await expect
    .element(screen.getByRole('tabpanel').getByRole('button', { name: 'What is attention?' }))
    .toBeVisible();
  expect(api.state.book.book_flashcards?.map((flashcard) => flashcard.origin)).toEqual(['manual']);
});

const suggestingForTheChapter = (suggestions: ChapterFlashcardSuggestions) => {
  const api = bookApi({
    book: aBookDetails({ chapters: [aChapter({ id: 10, name: 'On Attention' })] }),
  });
  worker.use(
    settingsWithAi(true),
    http.get('/api/v1/chapters/:chapterId/flashcard_suggestions', () =>
      HttpResponse.json(suggestions)
    ),
    ...api.handlers
  );
  return api;
};

const aSuggestion = (question: string) => ({ question, answer: 'Yes.' });

const suggestForTheChapter = async (suggestions: ChapterFlashcardSuggestions) => {
  suggestingForTheChapter(suggestions);
  const panel = await suggestFlashcards(
    await renderApp({ path: '/book/1/structure?chapterId=10' })
  );
  await expect
    .element(panel.getByRole('button', { name: 'Accept suggestion' }).first())
    .toBeVisible();
  return {
    panel,
    terms: panel.getByRole('list', { name: 'Terms' }),
    ideas: panel.getByRole('list', { name: 'Ideas' }),
  };
};

const ONE_TERM_TWO_IDEAS: ChapterFlashcardSuggestions = {
  terms: [aSuggestion('What is salience?')],
  ideas: [aSuggestion('Why does attention filter?'), aSuggestion('What does a filter cost?')],
};

test('a chapter with no digest suggests flashcards, and an accepted one is saved as generated', async () => {
  const api = suggestingForTheChapter({
    terms: [aSuggestion('What does attention filter?')],
    ideas: [],
  });

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  await expectSuggestionAccepted(screen, 'What does attention filter?');
  expect(api.state.book.book_flashcards?.map((flashcard) => flashcard.origin)).toEqual([
    'generated',
  ]);
});

test('an edited suggestion for a chapter is saved as manual, under that chapter', async () => {
  const api = suggestingForTheChapter({
    terms: [aSuggestion('What does attention filter?')],
    ideas: [],
  });

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  await expectSuggestionSavedFromDialog(
    screen,
    { question: 'What does attention filter?', answer: 'Yes.' },
    { answer: 'Noise.' }
  );
  expect(api.state.book.book_flashcards).toMatchObject([
    {
      question: 'What does attention filter?',
      answer: 'Noise.',
      chapter_id: 10,
      origin: 'manual',
    },
  ]);
});

test("a chapter's suggestions are grouped into terms, then ideas", async () => {
  const { terms, ideas } = await suggestForTheChapter(ONE_TERM_TWO_IDEAS);

  await expect.element(terms.getByRole('button', { name: 'What is salience?' })).toBeVisible();
  await expect
    .element(ideas.getByRole('button', { name: 'Why does attention filter?' }))
    .toBeVisible();
  await expect
    .element(ideas.getByRole('button', { name: 'What does a filter cost?' }))
    .toBeVisible();
  expect(
    terms.element().compareDocumentPosition(ideas.element()) & Node.DOCUMENT_POSITION_FOLLOWING
  ).toBeTruthy();
});

test('a chapter that teaches no terms shows its idea suggestions alone', async () => {
  const { terms, ideas } = await suggestForTheChapter({
    terms: [],
    ideas: [aSuggestion('Why does attention filter?')],
  });

  await expect
    .element(ideas.getByRole('button', { name: 'Why does attention filter?' }))
    .toBeVisible();
  expect(terms.elements()).toHaveLength(0);
});

test('a group whose suggestions are all taken disappears, and the last one offers new suggestions', async () => {
  const { panel, terms, ideas } = await suggestForTheChapter(ONE_TERM_TWO_IDEAS);

  await userEvent.click(terms.getByRole('button', { name: 'Reject suggestion' }));
  await expect.element(terms).not.toBeInTheDocument();
  await expect
    .element(ideas.getByRole('button', { name: 'Why does attention filter?' }))
    .toBeVisible();

  await userEvent.click(ideas.getByRole('button', { name: 'Accept suggestion' }).first());
  await expect
    .element(ideas.getByRole('button', { name: 'Why does attention filter?' }))
    .not.toBeInTheDocument();
  await expect
    .element(ideas.getByRole('button', { name: 'What does a filter cost?' }))
    .toBeVisible();
  await expect
    .element(panel.getByRole('button', { name: 'Why does attention filter?' }))
    .toBeVisible();

  await userEvent.click(ideas.getByRole('button', { name: 'Reject suggestion' }));
  await expect.element(ideas).not.toBeInTheDocument();
  await expect.element(panel.getByRole('button', { name: 'Suggest flashcards' })).toBeVisible();
});

test("editing a flashcard from a chapter's dialog updates it there", async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        chapters: [aChapter({ id: 10, name: 'On Attention' })],
        book_flashcards: [aFlashcard({ id: 700, chapter_id: 10 })],
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  await expectQuestionEditedInTab(screen, 'What is attention?', 'What does attention do?');
});

test('the keyboard can reject the last term and carry on into the ideas', async () => {
  const { terms, ideas } = await suggestForTheChapter(ONE_TERM_TWO_IDEAS);
  (terms.getByRole('button', { name: 'Reject suggestion' }).element() as HTMLElement).focus();

  await userEvent.keyboard('{Enter}');

  await expect.element(terms).not.toBeInTheDocument();
  await expect
    .element(ideas.getByRole('button', { name: 'Reject suggestion' }).first())
    .toHaveFocus();
});
