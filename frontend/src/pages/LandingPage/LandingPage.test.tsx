import type { DueFlashcard, LibraryStatistics, RecentCapture } from '@/api/generated/model';
import { formatTime } from '@/utils/date.ts';
import { aReadingActivity, aReadingSummary } from '@tests/fixtures/activity';
import { aBookCard, aBookDetails } from '@tests/fixtures/book';
import { aCapturedHighlight, aCapturedNote } from '@tests/fixtures/captures';
import { aDueFlashcard } from '@tests/fixtures/review';
import { renderApp } from '@tests/harness/renderApp';
import { doneButton, dueSection, rateGood, reviewDialog } from '@tests/harness/reviewDialog';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { atCompactViewport } from '@tests/harness/viewport';
import { bookApi } from '@tests/msw/bookApi';
import { libraryApi } from '@tests/msw/libraryApi';
import { reviewApi } from '@tests/msw/reviewApi';
import { worker } from '@tests/msw/worker';
import { DateTime } from 'luxon';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { page, userEvent } from 'vitest/browser';

/** Days named against the browser's clock, because the feed's day marks are. */
const today = DateTime.now().toFormat('yyyy-MM-dd');
const yesterday = DateTime.now().minus({ days: 1 }).toFormat('yyyy-MM-dd');

type Screen = Awaited<ReturnType<typeof renderApp>>;

const emptyBandOf = (screen: Screen, section: string) =>
  screen.getByRole('region', { name: section }).getByRole('status');

const EMMA = { id: 1, title: 'Emma' };
const DUNE = { id: 2, title: 'Dune' };
const ULYSSES = { id: 3, title: 'Ulysses' };
const HAMLET = { id: 4, title: 'Hamlet' };

const A_CAPTURED_LINE = 'A reader who never disagrees has not finished reading.';

/** A dashboard whose capture feed holds `captures` and whose grid is empty. */
const aFeedOf = (captures: RecentCapture[]) =>
  libraryApi([], [aBookCard({ title: 'Emma' })], null, null, captures);

/** A dashboard whose activity grid has one day on it, made of `book_ids`. */
const aDayOfReading = (
  book_ids: number[],
  books: { id: number; title: string }[],
  statistics: LibraryStatistics | null = null
) =>
  libraryApi(
    [],
    [aBookCard({ title: 'Emma' })],
    aReadingActivity({
      days: [{ date: '2026-03-01', pages: 40, level: 3, book_ids }],
      books,
    }),
    statistics
  );

test('a day says how much was read and which books it was spent on', async () => {
  worker.use(...aDayOfReading([EMMA.id, DUNE.id], [EMMA, DUNE]));

  const screen = await renderApp({ path: '/' });

  await expect
    .element(screen.getByRole('option', { name: /^40 pages on .+ — Emma, Dune$/ }))
    .toBeVisible();
});

test('a day spent grazing counts the books it does not name', async () => {
  worker.use(
    ...aDayOfReading([EMMA.id, DUNE.id, ULYSSES.id, HAMLET.id], [EMMA, DUNE, ULYSSES, HAMLET])
  );

  const screen = await renderApp({ path: '/' });

  await expect
    .element(screen.getByRole('option', { name: /Emma, Dune, Ulysses and 1 more$/ }))
    .toBeVisible();
});

test('the numbers beside the grid say what the year adds up to', async () => {
  worker.use(
    ...libraryApi(
      [],
      [aBookCard({ title: 'Emma' })],
      aReadingActivity({
        days: [{ date: '2026-03-01', pages: 40, level: 3, book_ids: [EMMA.id] }],
      }),
      aReadingSummary({
        // Named against the browser's clock, because that is the clock the
        // reader's "today" is decided on.
        last_read: DateTime.now().toFormat('yyyy-MM-dd'),
        reading_seconds_today: 25 * 60,
        streak_days: 4,
        days_read: 137,
        books_read: 42,
      })
    )
  );

  const screen = await renderApp({ path: '/' });

  await expect.element(screen.getByText('25m')).toBeVisible();
  await expect.element(screen.getByText('Today', { exact: true })).toBeVisible();
  await expect.element(screen.getByText('4 days')).toBeVisible();
  await expect.element(screen.getByText('137')).toBeVisible();
  await expect.element(screen.getByText('42')).toBeVisible();
});

test('a reader with nothing on the grid is shown the year empty', async () => {
  worker.use(...libraryApi([], [aBookCard({ title: 'Emma' })]));

  const screen = await renderApp({ path: '/' });

  await expect.element(emptyBandOf(screen, 'Reading activity')).toBeVisible();

  // A year of uncoloured squares rather than no grid: the section says what
  // will fill it instead of leaving a heading out of the dashboard.
  expect(screen.getByRole('option', { name: /^Nothing read on / }).elements()).toHaveLength(365);
});

test('an empty grid counts nothing beside it', async () => {
  worker.use(...libraryApi([], [aBookCard({ title: 'Emma' })]));

  const screen = await renderApp({ path: '/' });

  await expect.element(screen.getByRole('heading', { name: 'Reading activity' })).toBeVisible();
  // The numbers wait until there is something to count; a row of zeroes is
  // not what a new reader should meet first.
  expect(screen.getByText('Days read').elements()).toHaveLength(0);
  expect(screen.getByText('Current streak').elements()).toHaveLength(0);
});

test('the capture feed cuts the newest highlights and notes into days', async () => {
  worker.use(
    ...libraryApi([], [aBookCard({ title: 'Emma' })], null, null, [
      aCapturedHighlight({
        text: A_CAPTURED_LINE,
        day: today,
        captured_at: `${today}T20:00:00`,
      }),
      aCapturedNote({
        title: 'Koskela',
        day: yesterday,
        captured_at: `${yesterday}T19:05:00`,
      }),
    ])
  );

  const screen = await renderApp({ path: '/' });

  await expect.element(screen.getByText(A_CAPTURED_LINE)).toBeVisible();
  await expect.element(screen.getByRole('heading', { name: 'Today' })).toBeVisible();
  await expect.element(screen.getByRole('heading', { name: 'Yesterday' })).toBeVisible();
  await expect.element(screen.getByText('Koskela')).toBeVisible();
  await expect.element(screen.getByText('Character')).toBeVisible();
});

test('a capture opens the book page at the highlight it names', async () => {
  worker.use(
    ...aFeedOf([aCapturedHighlight({ id: 7, book_id: 3, text: 'The map is not the territory.' })])
  );

  const screen = await renderApp({ path: '/' });

  await expect
    .element(screen.getByRole('link', { name: /The map is not the territory/ }))
    .toHaveAttribute('href', '/book/3/highlights?highlightId=7');
});

test('a day the cap trimmed says how much of that book it left out', async () => {
  worker.use(
    ...aFeedOf([aCapturedHighlight({ book_id: 3, book_title: 'Bullshit Jobs', more_in_book: 5 })])
  );

  const screen = await renderApp({ path: '/' });

  await expect
    .element(screen.getByRole('link', { name: '+5 more in Bullshit Jobs that day' }))
    .toHaveAttribute('href', '/book/3/highlights?from=2026-08-30&to=2026-08-30');
});

test("a note's leftovers point at the book's notes, not at its highlights", async () => {
  worker.use(
    ...aFeedOf([aCapturedNote({ book_id: 3, book_title: 'Bullshit Jobs', more_in_book: 2 })])
  );

  const screen = await renderApp({ path: '/' });

  await expect
    .element(screen.getByRole('link', { name: '+2 more in Bullshit Jobs that day' }))
    .toHaveAttribute('href', '/book/3/notes');
});

test("a note's body is read as the markdown it is", async () => {
  worker.use(...aFeedOf([aCapturedNote({ text: 'The **first** programmer.' })]));

  const screen = await renderApp({ path: '/' });

  // In a tag of its own: rendered as source, the asterisks would be around it.
  const emphasised = screen.getByText('first');
  await expect.element(emphasised).toBeVisible();
  expect(emphasised.element().tagName).toBe('STRONG');
});

const LONG_TEXT = 'A reader who never disagrees has not finished reading. '.repeat(4).trim();

const LONG_CAPTURES = [aCapturedHighlight({ text: LONG_TEXT }), aCapturedNote({ text: LONG_TEXT })];

const captureBoxes = async (capture: RecentCapture) => {
  worker.use(...aFeedOf([capture]));
  const screen = await renderApp({ path: '/' });
  const text = screen.getByText(LONG_TEXT);
  await expect.element(text).toBeVisible();
  const time = screen.getByText(formatTime(capture.captured_at));
  const feed = screen.getByRole('region', { name: 'Recent highlights and notes' });
  const boxOf = (locator: typeof text) => locator.element().getBoundingClientRect();
  return { text: boxOf(text), time: boxOf(time), feed: boxOf(feed) };
};

test.each(LONG_CAPTURES)(
  "on a wide screen a $kind's text keeps to a readable width, and the section is no wider than its entry",
  async (capture) => {
    const { text, time, feed } = await captureBoxes(capture);

    expect(text.width).toBeGreaterThan(500);
    expect(text.width).toBeLessThan(640);
    expect(time.left - text.right).toBeLessThan(24);
    expect(feed.right - time.right).toBeLessThan(24);
  }
);

test.each(LONG_CAPTURES)(
  "on a tablet a $kind's text has the width of the page",
  async (capture) => {
    await page.viewport(1024, 768);
    try {
      const { text, time, feed } = await captureBoxes(capture);

      expect(text.width).toBeGreaterThan(800);
      expect(time.left - text.right).toBeLessThan(24);
      expect(feed.right - time.right).toBeLessThan(24);
    } finally {
      await page.viewport(1440, 900);
    }
  }
);

test('a reader who has captured nothing is told what will fill the feed', async () => {
  worker.use(...aFeedOf([]));

  const screen = await renderApp({ path: '/' });

  await expect
    .element(screen.getByRole('heading', { name: 'Recent highlights and notes' }))
    .toBeVisible();
  await expect.element(emptyBandOf(screen, 'Recent highlights and notes')).toBeVisible();
});

test('a user with no books can follow a link to the library page', async () => {
  worker.use(...libraryApi([], []));

  const screen = await renderApp({ path: '/' });
  await emptyBandOf(screen, 'Recent books').getByRole('link', { name: 'library page' }).click();

  await expect.element(screen.getByRole('button', { name: 'Upload EPUB' })).toBeVisible();
});

test('a first-time reader gets every section, each saying what will fill it', async () => {
  worker.use(...libraryApi([], []));

  const screen = await renderApp({ path: '/' });

  for (const section of ['Recent books', 'Reading activity', 'Recent highlights and notes']) {
    await expect.element(screen.getByRole('heading', { name: section })).toBeVisible();
    await expect.element(emptyBandOf(screen, section)).toBeVisible();
  }
});

const EMMA_FLASHCARD = aDueFlashcard({
  id: 901,
  book_id: EMMA.id,
  book_title: 'Emma',
  chapter_name: 'Volume I',
  question: 'Who does Emma try to match with Mr Elton',
});
const DUNE_FLASHCARD = aDueFlashcard({
  id: 902,
  book_id: DUNE.id,
  book_title: 'Dune',
  chapter_name: null,
  question: 'What is the spice called',
});

/** A dashboard with a day on the grid, its numbers, and `flashcards` due for review. */
const aDashboardDue = async (flashcards: DueFlashcard[]) => {
  const review = reviewApi({ flashcards });
  worker.use(...aDayOfReading([EMMA.id], [EMMA], aReadingSummary()));
  worker.use(...review.handlers);
  const screen = await renderApp({ path: '/' });
  await expect.element(screen.getByRole('heading', { name: 'Reading activity' })).toBeVisible();
  return { screen, state: review.state };
};

const startDueReview = (screen: Screen) => userEvent.click(dueSection(screen).getByRole('button'));

const reviewTheOnlyOne = async (screen: Screen) => {
  await startDueReview(screen);
  await rateGood(screen);
  await userEvent.click(doneButton(screen));
};

const aDaySquare = (screen: Screen) =>
  screen.getByRole('option', { name: /^40 pages on / }).element();

const squareSize = (screen: Screen) => Number(aDaySquare(screen).getAttribute('width'));

const gridDrawing = (screen: Screen) => aDaySquare(screen).closest('svg');

const gridBox = (screen: Screen) => gridDrawing(screen)?.getBoundingClientRect() ?? new DOMRect();

const statBox = (screen: Screen) => screen.getByText('Days read').element().getBoundingClientRect();

const dueCount = (screen: Screen, count: number) =>
  dueSection(screen).getByText(new RegExp(`^${count} flashcards? due`));

const dueCover = (screen: Screen, title: string) =>
  dueSection(screen).getByRole('img', { name: `${title} cover` });

const dueFlashcardsOf = (books: { id: number; title: string }[]) =>
  books.map((book) =>
    aDueFlashcard({ id: 900 + book.id, book_id: book.id, book_title: book.title })
  );

test('the due section counts the due flashcards and shows the covers of their books', async () => {
  const { screen } = await aDashboardDue([
    EMMA_FLASHCARD,
    DUNE_FLASHCARD,
    aDueFlashcard({ ...DUNE_FLASHCARD, id: 903 }),
  ]);

  await expect.element(dueCount(screen, 3)).toBeVisible();
  await expect.element(dueCover(screen, 'Emma')).toBeVisible();
  await expect.element(dueCover(screen, 'Dune')).toBeVisible();
});

test('the due section shows three covers and counts the flashcards of every book', async () => {
  const { screen } = await aDashboardDue(dueFlashcardsOf([EMMA, DUNE, ULYSSES, HAMLET]));

  await expect.element(dueCount(screen, 4)).toBeVisible();
  expect(dueSection(screen).getByRole('img').elements()).toHaveLength(3);
});

test('due flashcards that fail to load can be asked for again', async () => {
  const review = reviewApi({ flashcards: [EMMA_FLASHCARD] });
  worker.use(...aDayOfReading([EMMA.id], [EMMA]));
  worker.use(
    http.get('/api/v1/flashcards/due/books', () => HttpResponse.json(null, { status: 500 }))
  );
  const screen = await renderApp({ path: '/' });
  const failure = dueSection(screen).getByRole('alert');
  await expect.element(failure).toBeVisible();

  worker.use(...review.handlers);
  await userEvent.click(dueSection(screen).getByRole('button', { name: 'Try again' }));

  await expect.element(dueCount(screen, 1)).toBeVisible();
  await expect.element(failure).not.toBeInTheDocument();
});

test.each([
  ['Recent books', '/api/v1/books/recent'],
  ['Reading activity', '/api/v1/statistics/reading-activity'],
  ['Recent highlights and notes', '/api/v1/captures/recent'],
])('%s that fail to load say so and leave the rest of the page', async (section, endpoint) => {
  worker.use(...aDayOfReading([EMMA.id], [EMMA]));
  worker.use(http.get(endpoint, () => HttpResponse.json(null, { status: 500 })));

  const screen = await renderApp({ path: '/' });

  await expect
    .element(screen.getByRole('region', { name: section }).getByRole('alert'))
    .toBeVisible();
  expect(screen.getByRole('alert').elements()).toHaveLength(1);
});

test('the due section is left out when nothing is due', async () => {
  const { screen } = await aDashboardDue([]);
  await afterTheAnswersRender(screen.queryClient);

  expect(dueSection(screen).elements()).toHaveLength(0);
});

test('the due section starts a review of the due flashcards of every book', async () => {
  const { screen, state } = await aDashboardDue([EMMA_FLASHCARD, DUNE_FLASHCARD]);

  await startDueReview(screen);

  await expect.element(reviewDialog(screen).getByText(EMMA_FLASHCARD.question)).toBeVisible();
  await rateGood(screen);
  await expect.element(reviewDialog(screen).getByText(DUNE_FLASHCARD.question)).toBeVisible();
  expect(state.dueListRequests.every((request) => request.bookId === null)).toBe(true);
});

test('closing the review updates the due count', async () => {
  const { screen } = await aDashboardDue([EMMA_FLASHCARD, DUNE_FLASHCARD]);
  await startDueReview(screen);
  await rateGood(screen);
  await expect.element(reviewDialog(screen).getByText(DUNE_FLASHCARD.question)).toBeVisible();

  await userEvent.click(reviewDialog(screen).getByRole('button', { name: 'Close dialog' }));

  await expect.element(dueCount(screen, 1)).toBeVisible();
  await expect.element(dueCover(screen, 'Dune')).toBeVisible();
  await expect.element(dueCover(screen, 'Emma')).not.toBeInTheDocument();
});

test('reviewing every due flashcard takes the section away', async () => {
  const { screen } = await aDashboardDue([EMMA_FLASHCARD]);

  await reviewTheOnlyOne(screen);

  await expect.element(dueSection(screen)).not.toBeInTheDocument();
});

test('once the due section has gone, the same grid takes the room it leaves', async () => {
  const { screen } = await aDashboardDue([EMMA_FLASHCARD]);
  await expect.element(dueSection(screen)).toBeVisible();
  const grid = gridDrawing(screen);

  await reviewTheOnlyOne(screen);

  await expect.poll(() => squareSize(screen)).toBe(15);
  await expect.poll(() => gridBox(screen).left - statBox(screen).right).toBeGreaterThan(0);
  expect(gridDrawing(screen)).toBe(grid);
});

test('the grid draws smaller squares, with its numbers under it, to make room for the due section', async () => {
  const { screen } = await aDashboardDue([EMMA_FLASHCARD]);
  await expect.element(dueSection(screen)).toBeVisible();

  expect(squareSize(screen)).toBe(12);
  expect(statBox(screen).top).toBeGreaterThan(gridBox(screen).bottom);
});

test('with nothing due the grid keeps its larger squares and its numbers beside it', async () => {
  const { screen } = await aDashboardDue([]);
  await afterTheAnswersRender(screen.queryClient);

  expect(squareSize(screen)).toBe(15);
  expect(statBox(screen).right).toBeLessThan(gridBox(screen).left);
});

test('on a phone the due section fits the page', async () => {
  await atCompactViewport(async () => {
    const { screen } = await aDashboardDue(dueFlashcardsOf([EMMA, DUNE, ULYSSES]));
    await expect.element(dueSection(screen)).toBeVisible();

    const { scrollWidth, clientWidth } = document.documentElement;
    expect(scrollWidth).toBeLessThanOrEqual(clientWidth);
  });
});

test('on a phone the keyboard reaches the due section before the grid under it', async () => {
  await atCompactViewport(async () => {
    const { screen } = await aDashboardDue([EMMA_FLASHCARD]);
    const startReview = dueSection(screen).getByRole('button');
    await expect.element(startReview).toBeVisible();
    (startReview.element() as HTMLElement).focus();

    await userEvent.tab();

    await expect.element(screen.getByRole('listbox')).toHaveFocus();
  });
});

test('a new rating shows on the recent books when the user comes back to them', async () => {
  const { handlers, state } = bookApi({ book: aBookDetails({ title: 'Emma', rating: 2 }) });
  worker.use(
    http.get('/api/v1/books/recent', () =>
      HttpResponse.json({ items: [aBookCard({ title: 'Emma', rating: state.book.rating })] })
    ),
    ...libraryApi([]),
    ...handlers
  );
  const screen = await renderApp({ path: '/' });
  await expect.element(screen.getByRole('img', { name: '2 stars' })).toBeVisible();
  await screen.getByRole('heading', { name: 'Emma' }).click();

  const stars = screen.getByRole('radiogroup', { name: 'Rating' });
  await expect.element(stars).toBeVisible();
  (stars.getByRole('radio', { name: '2 stars' }).element() as HTMLElement).focus();
  await userEvent.keyboard('{ArrowRight}');
  await expect.poll(() => state.book.rating).toBe(2.5);

  window.history.back();
  await expect.element(screen.getByRole('heading', { name: 'Emma', level: 3 })).toBeVisible();
  await expect.element(screen.getByRole('img', { name: '2.5 stars' })).toBeVisible();
});
