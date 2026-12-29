import { getGetBookDetailsQueryKey } from '@/api/generated/books/books.ts';
import { formatDate } from '@/utils/date';
import { aBookCard, aBookDetails, aChapter, aHighlight } from '@tests/fixtures/book';
import { aNote } from '@tests/fixtures/notes';
import { aBookStatistics, aReadingSession } from '@tests/fixtures/sessions';
import { renderApp } from '@tests/harness/renderApp';
import { afterFrames } from '@tests/harness/settle';
import { atCompactViewport } from '@tests/harness/viewport';
import { bookApi } from '@tests/msw/bookApi';
import { libraryApi } from '@tests/msw/libraryApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse, type HttpHandler } from 'msw';
import { expect, test, vi } from 'vitest';
import { userEvent, type Locator } from 'vitest/browser';

const SHORT_DESCRIPTION = 'Short and complete.';
const SAFE_DESCRIPTION = 'Safe description.';
const ORIGINAL_DESCRIPTION = 'The original description.';
const DOOMED_DESCRIPTION = 'A description worth deleting.';

test('renders the book and its chapters', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({
      title: 'The Pragmatic Reader',
      authors: 'Ada Lovelace',
      chapters: [aChapter({ id: 10, name: 'On Attention' })],
    }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByRole('heading', { name: 'The Pragmatic Reader' })).toBeVisible();
  await expect.element(screen.getByRole('heading', { name: 'Ada Lovelace' })).toBeVisible();
  await expect.element(screen.getByText('On Attention')).toBeVisible();
});

test('the header shows how far through the book the reader has got', async () => {
  worker.use(...bookApi({ book: aBookDetails({ progress_percent: 63 }) }).handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect
    .element(screen.getByRole('progressbar', { name: /63%/ }))
    .toHaveAttribute('aria-valuenow', '63');
});

test('a book can be marked as not finished, and the chip keeps saying so', async () => {
  const { handlers, state } = bookApi({
    book: aBookDetails({ reading_stage: 'reading' }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await screen.getByRole('button', { name: 'Reading' }).click();
  await screen.getByRole('menuitem', { name: 'Did not finish' }).click();

  await expect.element(screen.getByRole('button', { name: 'Did not finish' })).toBeVisible();
  expect(state.book.reading_stage).toBe('did_not_finish');
});

const changeStage = async (
  from: { stage: 'reading' | 'reflected'; label: string },
  to: string,
  ...overrides: HttpHandler[]
) => {
  const { handlers, state } = bookApi({ book: aBookDetails({ reading_stage: from.stage }) });
  worker.use(
    ...overrides,
    ...handlers,
    http.get('/api/v1/books/:bookId/reflection', () =>
      HttpResponse.json({ book_id: 1, note_ids: [] })
    )
  );
  const screen = await renderApp({ path: '/book/1' });

  await screen.getByRole('button', { name: from.label }).click();
  await screen.getByRole('menuitem', { name: to }).click();
  return { screen, state };
};

const READING = { stage: 'reading', label: 'Reading' } as const;
const REFLECTED = { stage: 'reflected', label: 'Reflected' } as const;

test('finishing a book is celebrated, and leads on to its reflection', async () => {
  const { screen, state } = await changeStage(READING, 'Finished');

  const dialog = screen.getByRole('dialog');
  await expect.element(dialog).toBeVisible();
  expect(state.book.reading_stage).toBe('finished');

  await dialog.getByRole('button', { name: 'Reflect on the book' }).click();

  await expect
    .element(screen.getByRole('heading', { name: 'What is the book about?' }))
    .toBeVisible();
  await expect.element(dialog).not.toBeInTheDocument();
});

test('the reflection can wait, which leaves the finished book on screen', async () => {
  const { screen } = await changeStage(READING, 'Finished');

  await screen.getByRole('dialog').getByRole('button', { name: 'Not now' }).click();

  await expect.element(screen.getByRole('button', { name: 'Finished' })).toBeVisible();
  await expect.element(screen.getByRole('dialog')).not.toBeInTheDocument();
});

test('stepping back from reflected to finished is not celebrated', async () => {
  const { screen } = await changeStage(REFLECTED, 'Finished');

  await expect.element(screen.getByRole('button', { name: 'Finished' })).toBeVisible();
  expect(screen.getByRole('dialog').elements()).toHaveLength(0);
});

test('a book that could not be set to finished is not celebrated', async () => {
  const { screen } = await changeStage(
    READING,
    'Finished',
    http.put('/api/v1/books/:bookId/reading-stage', () => new HttpResponse(null, { status: 500 }))
  );

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect.element(screen.getByRole('button', { name: 'Reading' })).toBeVisible();
  expect(screen.getByRole('dialog').elements()).toHaveLength(0);
});

test('a reading stage that landed is marked saved', async () => {
  const { screen } = await changeStage(READING, 'Did not finish');

  await expect.element(screen.getByText('Saved', { exact: true })).toBeVisible();
});

test('a reading stage that failed to save is not marked saved', async () => {
  const { screen } = await changeStage(
    READING,
    'Did not finish',
    http.put('/api/v1/books/:bookId/reading-stage', () => new HttpResponse(null, { status: 500 }))
  );

  await expect.element(screen.getByRole('alert')).toBeVisible();
  expect(screen.getByText('Saved', { exact: true }).elements()).toHaveLength(0);
});

const ratingOf = (scope: Pick<Locator, 'getByRole'>) =>
  scope.getByRole('radiogroup', { name: 'Rating' });

/** Clicks the half of a star that stands for `stars`. */
const clickStars = async (group: Locator, stars: number) => {
  await expect.element(group).toBeVisible();
  const { width, height } = group.element().getBoundingClientRect();
  await group.click({ position: { x: (width * (stars - 0.25)) / 5, y: height / 2 } });
};

/** Puts the keyboard focus on the current rating, and hands the stars back. */
const focusStars = async (scope: Pick<Locator, 'getByRole'>, current: string) => {
  const rating = ratingOf(scope);
  await expect.element(rating).toBeVisible();
  (rating.getByRole('radio', { name: current }).element() as HTMLElement).focus();
  return rating;
};

const openRatedBook = async (rating: number | null, ...overrides: HttpHandler[]) => {
  const { handlers, state } = bookApi({ book: aBookDetails({ rating }) });
  worker.use(...overrides, ...handlers);
  const screen = await renderApp({ path: '/book/1' });
  return { screen, state };
};

test('a book is rated in half stars, and clicking its rating again clears it', async () => {
  const { screen, state } = await openRatedBook(null);
  const rating = ratingOf(screen);
  await expect.element(rating.getByRole('radio', { name: 'Not rated' })).toBeChecked();

  await clickStars(rating, 3.5);

  await expect.poll(() => state.book.rating).toBe(3.5);
  await expect.element(rating.getByRole('radio', { name: '3.5 stars' })).toBeChecked();

  await clickStars(rating, 3.5);

  await expect.poll(() => state.book.rating).toBeNull();
  await expect.element(rating.getByRole('radio', { name: 'Not rated' })).toBeChecked();
});

test('a book is rated and cleared from the keyboard', async () => {
  const { screen, state } = await openRatedBook(2);
  const rating = await focusStars(screen, '2 stars');

  await userEvent.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}');

  await expect.poll(() => state.book.rating).toBe(3.5);
  await expect.element(rating.getByRole('radio', { name: '3.5 stars' })).toBeChecked();

  await userEvent.keyboard('{ArrowRight}{ArrowRight}{ArrowRight}{ArrowRight}');

  await expect.poll(() => state.book.rating).toBeNull();
  await expect.element(rating.getByRole('radio', { name: 'Not rated' })).toBeChecked();
});

test('a rating that failed to save is reported and goes back to the old one', async () => {
  const { screen } = await openRatedBook(
    2,
    http.patch('/api/v1/books/:bookId', () => new HttpResponse(null, { status: 500 }))
  );

  await clickStars(ratingOf(screen), 5);

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect.element(ratingOf(screen).getByRole('radio', { name: '2 stars' })).toBeChecked();
});

test('a rating from the keyboard that failed to save takes its stars back', async () => {
  const { screen } = await openRatedBook(
    2,
    http.patch('/api/v1/books/:bookId', () => new HttpResponse(null, { status: 500 }))
  );
  const rating = await focusStars(screen, '2 stars');

  await userEvent.keyboard('{ArrowRight}');

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect.element(rating.getByRole('radio', { name: '2 stars' })).toHaveFocus();
});

test('a finished book can be rated before going on to reflect on it', async () => {
  const { screen, state } = await changeStage(READING, 'Finished');
  const dialog = screen.getByRole('dialog');

  await clickStars(ratingOf(dialog), 4.5);

  await expect.poll(() => state.book.rating).toBe(4.5);
  await expect.element(ratingOf(dialog).getByRole('radio', { name: '4.5 stars' })).toBeChecked();
  await expect.element(dialog.getByRole('button', { name: 'Reflect on the book' })).toBeVisible();
});

test('the statistics strip counts highlights, notes, flashcards and sessions', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({
      chapters: [aChapter({ highlights: [aHighlight({ id: 300 }), aHighlight({ id: 301 })] })],
    }),
    notes: [aNote({ id: 1 }), aNote({ id: 2, kind: null })],
    sessionTotal: 8,
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByText('2 highlights')).toBeVisible();
  await expect.element(screen.getByText('2 notes')).toBeVisible();
  await expect.element(screen.getByText('0 flashcards')).toBeVisible();
  await expect.element(screen.getByText('8 sessions')).toBeVisible();
});

test('the statistics strip dates the last reading by when the last session ended', async () => {
  const { handlers } = bookApi({
    book: aBookDetails(),
    sessions: [aReadingSession({ start_time: '2026-10-12T12:00:00Z' })],
    statistics: aBookStatistics({ last_reading_session_end: '2026-10-13T12:00:00Z' }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect
    .element(screen.getByText(`Last read ${formatDate('2026-10-13T12:00:00Z')}`))
    .toBeVisible();
});

// Gists are auto-generated per chapter and the Notes tab hides them by
// default, so counting them here would show a total the tab never matches.
test('the note count leaves out gists', async () => {
  const { handlers } = bookApi({
    book: aBookDetails(),
    notes: [aNote({ id: 1 }), aNote({ id: 2, kind: 'gist' }), aNote({ id: 3, kind: 'gist' })],
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByText('1 note')).toBeVisible();
});

test('a description renders as markdown and starts collapsed', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({
      description: '**Winner** of nothing.\n\n' + 'A long sentence about attention. '.repeat(40),
    }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByText('Winner')).toBeVisible();
  await expect.element(screen.getByRole('button', { name: 'Show more' })).toBeVisible();

  await screen.getByRole('button', { name: 'Show more' }).click();

  await expect.element(screen.getByRole('button', { name: 'Show less' })).toBeVisible();
});

test('a long description fills the room beside the cover without pushing the page down', async () => {
  const paragraph = 'A long sentence about attention. '.repeat(40);
  const { handlers } = bookApi({ book: aBookDetails({ description: paragraph }) });
  worker.use(...handlers);
  const screen = await renderApp({ path: '/book/1' });
  const showMore = screen.getByRole('button', { name: 'Show more' });
  await expect.element(showMore).toBeVisible();

  const statistics = screen.getByRole('separator').first().element().getBoundingClientRect();
  const stage = screen.getByRole('button', { name: 'Set stage' }).element().getBoundingClientRect();
  const room = statistics.top - showMore.element().getBoundingClientRect().bottom;

  expect(room).toBeLessThan(60);
  expect(statistics.top).toBeLessThan(stage.top);
});

test('a description that already fits shows no expand toggle', async () => {
  const { handlers } = bookApi({ book: aBookDetails({ description: SHORT_DESCRIPTION }) });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByText(SHORT_DESCRIPTION)).toBeVisible();
  await expect(screen.getByRole('button', { name: 'Show more' }).query()).toBeNull();
});

test('a book with no description shows no description controls', async () => {
  const { handlers } = bookApi({ book: aBookDetails({ description: null }) });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByRole('heading', { name: 'The Pragmatic Reader' })).toBeVisible();
  await expect(screen.getByRole('button', { name: 'Show more' }).query()).toBeNull();
});

test('html in a publisher description renders as markup, not as visible tags', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({ description: '<p>From the <em>publisher</em>.</p>' }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByText('publisher')).toBeVisible();
  await expect(screen.getByText('<p>', { exact: false }).query()).toBeNull();
});

test('a dangerous payload in a description is stripped by the sanitiser, not just hidden by rehypeRaw', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({
      description: `${SAFE_DESCRIPTION}\n\n<img src="x" onerror="alert(1)"><script>alert(1)</script>`,
    }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await expect.element(screen.getByText(SAFE_DESCRIPTION)).toBeVisible();
  expect(screen.container.querySelector('script')).toBeNull();
  expect(screen.container.querySelector('img[onerror]')).toBeNull();
});

test('a description can be written in the manage dialog and appears in the header', async () => {
  const { handlers, state } = bookApi({ book: aBookDetails({ description: null }) });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await screen.getByRole('button', { name: 'Manage book' }).click();
  await screen.getByRole('textbox', { name: 'Description' }).fill('A book about **attention**.');
  await screen.getByRole('button', { name: 'Save' }).click();

  // The dialog's own textarea contains the raw typed text while the save is
  // in flight, so 'attention' can substring-match it even before the header
  // re-renders. Wait for the dialog to close first, so the assertion below
  // is only provable once the header itself carries the saved description.
  await expect.element(screen.getByRole('dialog')).not.toBeInTheDocument();
  await expect.element(screen.getByText('attention')).toBeVisible();
  expect(state.book.description).toBe('A book about **attention**.');
});

test('a failed description save reports the error and keeps the typed edit and the original description', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({ description: ORIGINAL_DESCRIPTION }),
  });
  worker.use(...handlers);
  // Registered last, so it takes precedence over the happy-path PATCH above.
  worker.use(http.patch('/api/v1/books/:bookId', () => new HttpResponse(null, { status: 500 })));

  const screen = await renderApp({ path: '/book/1' });
  await expect.element(screen.getByText(ORIGINAL_DESCRIPTION)).toBeVisible();

  await screen.getByRole('button', { name: 'Manage book' }).click();
  await screen.getByRole('textbox', { name: 'Description' }).fill('A doomed edit about attention.');
  await screen.getByRole('button', { name: 'Save' }).click();

  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'Failed to save description' }))
    .toBeVisible();

  // The dialog stayed open with the reader's typed text still in the field...
  const dialog = screen.getByRole('dialog');
  await expect.element(dialog).toBeInTheDocument();
  await expect
    .element(dialog.getByRole('textbox', { name: 'Description' }))
    .toHaveValue('A doomed edit about attention.');

  // ...and closing without retrying leaves the original description on screen.
  await dialog.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect.element(screen.getByText(ORIGINAL_DESCRIPTION)).toBeVisible();

  // Reopening must not resurrect the abandoned draft: the field should show
  // the real description, not the text left over from the failed save.
  await screen.getByRole('button', { name: 'Manage book' }).click();
  await expect
    .element(screen.getByRole('textbox', { name: 'Description' }))
    .toHaveValue(ORIGINAL_DESCRIPTION);
});

test('shortening an expanded description collapses it again', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({ description: 'A long sentence about attention. '.repeat(40) }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });
  await screen.getByRole('button', { name: 'Show more' }).click();
  await expect.element(screen.getByRole('button', { name: 'Show less' })).toBeVisible();

  await screen.getByRole('button', { name: 'Manage book' }).click();
  await screen.getByRole('textbox', { name: 'Description' }).fill(SHORT_DESCRIPTION);
  await screen.getByRole('button', { name: 'Save' }).click();

  await expect.element(screen.getByRole('dialog')).not.toBeInTheDocument();
  await expect.element(screen.getByText(SHORT_DESCRIPTION)).toBeVisible();
  await expect(screen.getByRole('button', { name: 'Show less' }).query()).toBeNull();
  await expect(screen.getByRole('button', { name: 'Show more' }).query()).toBeNull();
});

test('a description arriving while the dialog is open does not overwrite the draft', async () => {
  const { handlers } = bookApi({ book: aBookDetails({ description: ORIGINAL_DESCRIPTION }) });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });

  await screen.getByRole('button', { name: 'Manage book' }).click();
  await screen.getByRole('textbox', { name: 'Description' }).fill('A draft about attention.');

  // The same book edited on another device, landing as a refetch would: the
  // reader is mid-sentence and must not lose what they typed.
  screen.queryClient.setQueryData(getGetBookDetailsQueryKey(1), {
    ...aBookDetails({ description: 'Written somewhere else.' }),
  });

  // The header behind the dialog is inert while the modal is open, so a
  // locator cannot see it. Asserting on the DOM proves the newer description really
  // reached the page, which is what makes the draft assertion below meaningful
  // rather than a race the fix happens to win.
  await expect.poll(() => document.body.textContent).toContain('Written somewhere else.');
  await expect
    .element(screen.getByRole('textbox', { name: 'Description' }))
    .toHaveValue('A draft about attention.');
});

test('clearing the description removes it from the header', async () => {
  const { handlers, state } = bookApi({
    book: aBookDetails({ description: DOOMED_DESCRIPTION }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1' });
  await expect.element(screen.getByText(DOOMED_DESCRIPTION)).toBeVisible();

  await screen.getByRole('button', { name: 'Manage book' }).click();
  await screen.getByRole('textbox', { name: 'Description' }).fill('');
  await screen.getByRole('button', { name: 'Save' }).click();

  await expect.element(screen.getByRole('dialog')).not.toBeInTheDocument();
  await expect.element(screen.getByText(DOOMED_DESCRIPTION)).not.toBeInTheDocument();
  expect(state.book.description).toBeNull();
});

test('deleting a book returns to the library', async () => {
  worker.use(...bookApi({ book: aBookDetails() }).handlers, ...libraryApi([aBookCard()]));

  const screen = await renderApp({ path: '/book/1' });

  await screen.getByRole('button', { name: 'Manage book' }).click();
  await screen.getByRole('button', { name: 'Delete', exact: true }).click();
  await screen
    .getByRole('alertdialog')
    .getByRole('button', { name: 'Delete', exact: true })
    .click();

  await expect.element(screen.getByRole('heading', { name: 'Library', exact: true })).toBeVisible();
  expect(window.location.pathname).toBe('/library');
});

/** The width of the column the current tab's content is laid out in. */
const contentWidth = (screen: Awaited<ReturnType<typeof renderApp>>) =>
  screen.getByRole('main').elements()[0].getBoundingClientRect().width;

test('every tab lays its content out in the same column', async () => {
  worker.use(...bookApi({ book: aBookDetails() }).handlers);

  const screen = await renderApp({ path: '/book/1/highlights' });
  await expect.element(screen.getByRole('heading', { name: 'Highlights' })).toBeVisible();
  const withRail = contentWidth(screen);

  // Structure has no right rail; the shell reserves its column regardless, so
  // moving between the two must not reflow the page.
  await screen.router.navigate({ to: '/book/$bookId/structure', params: { bookId: '1' } });
  await expect.element(screen.getByRole('heading', { name: 'Structure' })).toBeVisible();

  expect(contentWidth(screen)).toBe(withRail);
});

test('a tab renders its right rail into the shell, not inside its own content', async () => {
  worker.use(
    // ChapterNav lists only chapters that have highlights.
    ...bookApi({
      book: aBookDetails({
        chapters: [aChapter({ id: 10, highlights: [aHighlight({ id: 300 })] })],
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights' });
  const chapters = screen.getByRole('list', { name: 'Chapters' });
  await expect.element(chapters).toBeVisible();

  // The rail used to sit inside the tab's own grid, which is what made the
  // content column a different width here than on a tab without one.
  expect(screen.getByRole('main').getByRole('list', { name: 'Chapters' }).elements()).toHaveLength(
    0
  );
});

/** On a phone the book header alone used to fill the screen after a tab change. */
test('switching tabs on mobile brings the tab heading into view', async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        chapters: [aChapter({ id: 10, highlights: [aHighlight({ id: 300 })] })],
      }),
    }).handlers
  );

  await atCompactViewport(async () => {
    const screen = await renderApp({ path: '/book/1/structure' });
    await expect.element(screen.getByRole('heading', { name: 'Structure' })).toBeVisible();
    expect(window.scrollY).toBe(0);

    await screen.getByRole('button', { name: 'Highlights' }).click();

    const heading = screen.getByRole('heading', { name: 'Highlights' });
    await expect.element(heading).toBeVisible();
    // Polled: the snap is a smooth scroll, so the heading arrives over several
    // frames.
    await vi.waitFor(() => {
      // Clear of the sticky 56px app bar with air to spare, and high enough
      // that the book header is off screen.
      expect(heading.element().getBoundingClientRect().top).toBeGreaterThan(72);
      expect(heading.element().getBoundingClientRect().top).toBeLessThan(120);
    });
  });
});

/** A book opens at its own top, header and all, rather than at its first tab. */
test('opening a book on mobile leaves the page at the top', async () => {
  worker.use(...bookApi({ book: aBookDetails({ title: 'The Pragmatic Reader' }) }).handlers);

  await atCompactViewport(async () => {
    const screen = await renderApp({ path: '/book/1/structure' });
    await expect
      .element(screen.getByRole('heading', { name: 'The Pragmatic Reader' }))
      .toBeVisible();

    // Settled rather than polled: an unwanted snap lands a frame or two in.
    await afterFrames(3);
    expect(window.scrollY).toBe(0);
  });
});
