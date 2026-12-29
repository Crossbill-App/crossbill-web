import type { Book } from '@/api/generated/model';
import { aBookCard, aBookDetails } from '@tests/fixtures/book';
import { fakeTheClock } from '@tests/harness/fakeClock';
import { renderApp } from '@tests/harness/renderApp';
import { atCompactViewport } from '@tests/harness/viewport';
import { bookApi } from '@tests/msw/bookApi';
import { aHold } from '@tests/msw/hold';
import { libraryApi } from '@tests/msw/libraryApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test, vi } from 'vitest';
import { page, userEvent } from 'vitest/browser';

const SEARCH_PLACEHOLDER = 'Search books by title or author...';

test('a book card shows what the reader has made of the book', async () => {
  worker.use(
    ...libraryApi([
      aBookCard({
        title: 'The Pragmatic Reader',
        highlight_count: 412,
        note_count: 6,
        flashcard_count: 38,
      }),
    ])
  );

  const screen = await renderApp({ path: '/library' });

  await expect.element(screen.getByRole('img', { name: '412 highlights' })).toBeVisible();
  await expect.element(screen.getByRole('img', { name: '6 notes' })).toBeVisible();
  await expect.element(screen.getByRole('img', { name: '38 flashcards' })).toBeVisible();
});

test('a count the book has none of is left off the card', async () => {
  worker.use(
    ...libraryApi([
      aBookCard({ title: 'Untouched', highlight_count: 3, note_count: 0, flashcard_count: 0 }),
    ])
  );

  const screen = await renderApp({ path: '/library' });

  await expect.element(screen.getByRole('img', { name: '3 highlights' })).toBeVisible();
  expect(screen.getByRole('img', { name: /notes?$/ }).query()).toBeNull();
  expect(screen.getByRole('img', { name: /flashcards?$/ }).query()).toBeNull();
});

test('a single count reads in the singular', async () => {
  worker.use(...libraryApi([aBookCard({ highlight_count: 1, note_count: 1 })]));

  const screen = await renderApp({ path: '/library' });

  await expect.element(screen.getByRole('img', { name: '1 highlight' })).toBeVisible();
  await expect.element(screen.getByRole('img', { name: '1 note' })).toBeVisible();
});

test('a book nobody has marked up carries no strip', async () => {
  worker.use(
    ...libraryApi([
      aBookCard({ title: 'Untouched', highlight_count: 0, note_count: 0, flashcard_count: 0 }),
    ])
  );

  const screen = await renderApp({ path: '/library' });

  await expect.element(screen.getByText('Untouched')).toBeVisible();
  expect(screen.getByTestId('book-counts').query()).toBeNull();
});

test('a card shows the rating of a rated book only', async () => {
  worker.use(
    ...libraryApi([
      aBookCard({ id: 1, title: 'Rated', rating: 3.5 }),
      aBookCard({ id: 2, title: 'Unrated', rating: null }),
    ])
  );

  const screen = await renderApp({ path: '/library' });

  await expect
    .element(
      screen.getByRole('link', { name: /Rated/ }).first().getByRole('img', { name: '3.5 stars' })
    )
    .toBeVisible();
  expect(screen.getByRole('img', { name: /stars?$/ }).elements()).toHaveLength(1);
});

test('the link of a book carries its full title and authors, however long', async () => {
  const title = 'How to Read a Book: The Classic Guide to Intelligent Reading';
  const authors = 'Mortimer J. Adler, Charles Van Doren';
  worker.use(...libraryApi([aBookCard({ title, authors })]));

  const screen = await renderApp({ path: '/library' });

  const link = screen.getByRole('link', { name: title });
  await expect.element(link).toBeVisible();
  await expect.element(link).toHaveAccessibleName(expect.stringContaining(authors));
});

test('a link to the old all-books page still finds the books it searched for', async () => {
  worker.use(...libraryApi([aBookCard({ title: 'The Pragmatic Reader' })]));

  const screen = await renderApp({ path: '/?search=pragmatic&page=1' });

  await expect.element(screen.getByText('The Pragmatic Reader')).toBeVisible();
  expect(window.location.pathname).toBe('/library');
  expect(window.location.search).toContain('search=pragmatic');
});

test('the search runs on Enter, not while the query is still being typed', async () => {
  fakeTheClock();
  worker.use(
    http.get('/api/v1/books/', ({ request }) => {
      const query = new URL(request.url).searchParams.get('search');
      const books = [aBookCard({ title: query ? 'The Pragmatic Reader' : 'Every Book' })];
      return HttpResponse.json({ items: books, total: books.length, offset: 0, limit: 32 });
    }),
    ...libraryApi([])
  );

  const screen = await renderApp({ path: '/library' });
  await expect.element(screen.getByText('Every Book')).toBeVisible();

  await userEvent.fill(screen.getByPlaceholder(SEARCH_PLACEHOLDER), 'pragmatic');

  // A half-typed query stays in the box however long the reader pauses.
  await vi.advanceTimersByTimeAsync(60_000);
  expect(window.location.search).not.toContain('search=');
  await expect.element(screen.getByText('Every Book')).toBeVisible();

  await userEvent.keyboard('{Enter}');

  await expect.element(screen.getByText('The Pragmatic Reader')).toBeVisible();
  expect(window.location.search).toContain('search=pragmatic');
});

test('an empty library offers nothing to search', async () => {
  worker.use(...libraryApi([]));

  const screen = await renderApp({ path: '/library' });

  await expect.element(screen.getByRole('status')).toBeVisible();
  expect(screen.getByPlaceholder(SEARCH_PLACEHOLDER).elements()).toHaveLength(0);
});

test('a search that matches no book keeps the search field', async () => {
  worker.use(...libraryApi([]));

  const screen = await renderApp({ path: '/library?search=pragmatic' });

  await expect.element(screen.getByRole('status')).toBeVisible();
  await expect.element(screen.getByPlaceholder(SEARCH_PLACEHOLDER)).toHaveValue('pragmatic');
});

const anEpub = (name = 'book.epub') =>
  new File([new Uint8Array([0x50, 0x4b, 0x03, 0x04])], name, { type: 'application/epub+zip' });

// The picker is the browser's own dialog, so the file goes straight to the input it fills.
const chooseFile = async (file: File) => {
  await userEvent.upload(document.querySelector<HTMLInputElement>('input[type="file"]')!, file);
};

test('uploading an EPUB adds the book and opens it', async () => {
  const uploaded: string[] = [];
  worker.use(
    ...libraryApi([]),
    http.post('/api/v1/books/', async ({ request }) => {
      const epub = (await request.formData()).get('epub');
      uploaded.push(epub instanceof File ? epub.name : '');
      return HttpResponse.json(
        {
          id: 7,
          title: 'Uploaded Book',
          created_at: '2026-01-01T00:00:00Z',
          updated_at: '2026-01-01T00:00:00Z',
        } satisfies Book,
        { status: 201 }
      );
    }),
    ...bookApi({ book: aBookDetails({ id: 7, title: 'Uploaded Book' }) }).handlers
  );

  const screen = await renderApp({ path: '/library' });
  await expect.element(screen.getByRole('status')).toBeVisible();

  await chooseFile(anEpub('dune.epub'));

  await expect.element(screen.getByRole('heading', { name: 'Uploaded Book' })).toBeVisible();
  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'Uploaded Book' }))
    .toBeVisible();
  expect(window.location.pathname).toBe('/book/7/structure');
  expect(uploaded).toEqual(['dune.epub']);
});

test('an EPUB already in the library is rejected and the library stays open', async () => {
  worker.use(
    ...libraryApi([]),
    http.post('/api/v1/books/', () =>
      HttpResponse.json({ error: 'Conflict', message: 'Book already exists' }, { status: 409 })
    )
  );

  const screen = await renderApp({ path: '/library' });
  await expect.element(screen.getByRole('status')).toBeVisible();

  await chooseFile(anEpub());

  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'already in your library' }))
    .toBeVisible();
  expect(window.location.pathname).toBe('/library');
});

test('a file that is not an EPUB is rejected without being sent', async () => {
  let posts = 0;
  worker.use(
    ...libraryApi([]),
    http.post('/api/v1/books/', () => {
      posts += 1;
      return new HttpResponse(null, { status: 201 });
    })
  );

  const screen = await renderApp({ path: '/library' });
  await expect.element(screen.getByRole('status')).toBeVisible();

  await chooseFile(new File(['plain text'], 'notes.txt', { type: 'text/plain' }));

  await expect.element(screen.getByRole('alert')).toBeVisible();
  expect(posts).toBe(0);
});

const SHELF = [
  aBookCard({
    id: 1,
    title: 'Alpha',
    reading_stage: 'reading',
    created_at: '2026-01-02T00:00:00Z',
  }),
  aBookCard({
    id: 2,
    title: 'Beta',
    reading_stage: 'finished',
    created_at: '2026-01-03T00:00:00Z',
  }),
  aBookCard({ id: 3, title: 'Gamma', reading_stage: null, created_at: '2026-01-01T00:00:00Z' }),
];

/** Answers the list the way the backend does for the queries these tests make. */
const aFilterableLibrary = (
  beforeAnswer: (query: URLSearchParams) => Promise<void> | void = () => {}
) => [
  http.get('/api/v1/books/', async ({ request }) => {
    const query = new URL(request.url).searchParams;
    await beforeAnswer(query);
    const stages = query.getAll('reading_stage');
    const field = query.get('sort') === 'date_added' ? 'created_at' : 'title';
    const books = SHELF.filter(
      (book) => stages.length === 0 || stages.includes(book.reading_stage ?? 'no_stage')
    ).sort((a, b) => a[field].localeCompare(b[field]));
    if (query.get('order') === 'desc') books.reverse();
    const offset = Number(query.get('offset'));
    return HttpResponse.json({
      items: books.slice(offset),
      total: books.length,
      offset,
      limit: 32,
    });
  }),
  ...libraryApi([]),
];

// Hidden ones too: an open popover or drawer hides the page behind it from assistive technology.
const expectTitles = (titles: string[]) =>
  expect
    .poll(() =>
      page
        .getByRole('heading', { level: 3, includeHidden: true })
        .elements()
        .map((heading) => heading.textContent)
    )
    .toEqual(titles);

const chooseInSortMenu = async (name: string) => {
  await userEvent.click(page.getByRole('button', { name: /^Sort by/ }));
  await userEvent.click(page.getByRole('menuitemradio', { name }));
};

const openStageOptions = async () => {
  await userEvent.click(page.getByRole('button', { name: 'Stage' }));
  return page.getByRole('group', { name: 'Reading stage' });
};

const openTheLibrary = async () => {
  const screen = await renderApp({ path: '/library' });
  await expectTitles(['Alpha', 'Beta', 'Gamma']);
  return screen;
};

test('picking stages narrows the library, and dropping one narrows it further', async () => {
  worker.use(...aFilterableLibrary());
  const screen = await openTheLibrary();

  const options = await openStageOptions();
  await userEvent.click(options.getByRole('button', { name: 'Reading' }));
  await expectTitles(['Alpha']);
  await userEvent.click(options.getByRole('button', { name: 'No stage' }));
  await expectTitles(['Alpha', 'Gamma']);
  await expect.element(screen.getByText('2 books')).toBeVisible();

  await userEvent.click(options.getByRole('button', { name: 'Reading' }));
  await expectTitles(['Gamma']);
});

test('a selected stage is dropped from its pill', async () => {
  worker.use(...aFilterableLibrary());
  const screen = await renderApp({ path: '/library?stages=["reading","finished"]' });
  await expectTitles(['Alpha', 'Beta']);

  // The pill takes the key; its cross is decoration to assistive technology.
  screen.getByRole('button', { name: 'Finished' }).element().focus();
  await userEvent.keyboard('{Delete}');

  await expectTitles(['Alpha']);
});

test('a date sort starts with the newest and can be reversed', async () => {
  worker.use(...aFilterableLibrary());
  await openTheLibrary();

  await chooseInSortMenu('Date added');
  await expectTitles(['Beta', 'Alpha', 'Gamma']);

  await chooseInSortMenu('Oldest first');
  await expectTitles(['Gamma', 'Alpha', 'Beta']);
});

test('changing the sort goes back to the first page', async () => {
  worker.use(...aFilterableLibrary());
  await renderApp({ path: '/library?page=2' });

  await chooseInSortMenu('Z to A');

  await expectTitles(['Gamma', 'Beta', 'Alpha']);
});

test('clearing filters that match no book keeps the sort', async () => {
  worker.use(...aFilterableLibrary());
  const screen = await renderApp({ path: '/library?stages=["skimming"]&sort=date_added' });

  await expect.element(screen.getByRole('status')).toBeVisible();
  await userEvent.click(screen.getByRole('button', { name: 'Clear filters' }));

  await expectTitles(['Beta', 'Alpha', 'Gamma']);
});

test('the books stay on screen while a filter loads', async () => {
  const answer = aHold();
  worker.use(
    ...aFilterableLibrary((query) => (query.has('reading_stage') ? answer.released : undefined))
  );
  await openTheLibrary();

  const options = await openStageOptions();
  await userEvent.click(options.getByRole('button', { name: 'Reading' }));

  await expect.poll(() => window.location.search).toContain('reading');
  await expectTitles(['Alpha', 'Beta', 'Gamma']);
  answer.release();
  await expectTitles(['Alpha']);
});

test('a phone filters and sorts from one drawer', async () => {
  await atCompactViewport(async () => {
    worker.use(...aFilterableLibrary());
    const screen = await openTheLibrary();

    await userEvent.click(screen.getByRole('button', { name: 'Filter and sort' }));
    const options = screen.getByRole('group', { name: 'Reading stage' });
    await userEvent.click(options.getByRole('button', { name: 'Reading' }));
    await userEvent.click(options.getByRole('button', { name: 'Finished' }));
    await userEvent.click(screen.getByRole('button', { name: 'Date added' }));
    await userEvent.click(screen.getByRole('button', { name: 'Close', exact: true }));

    await expectTitles(['Beta', 'Alpha']);
  });
});

test('two stages picked before the page has rendered both count', async () => {
  worker.use(...aFilterableLibrary());
  await openTheLibrary();
  const options = await openStageOptions();
  const reading = options.getByRole('button', { name: 'Reading' }).element() as HTMLElement;
  const finished = options.getByRole('button', { name: 'Finished' }).element() as HTMLElement;

  reading.click();
  finished.click();

  await expectTitles(['Alpha', 'Beta']);
});

test('a page the list no longer reaches falls back to the last one', async () => {
  worker.use(...aFilterableLibrary());

  await renderApp({ path: '/library?stages=["reading"]&page=4' });

  await expectTitles(['Alpha']);
});

test('a book moved to another stage leaves the list filtered by the old one', async () => {
  const { handlers, state } = bookApi({
    book: aBookDetails({ id: 1, title: 'Alpha', reading_stage: 'reading' }),
  });
  worker.use(
    http.get('/api/v1/books/', () => {
      const books = state.book.reading_stage === 'reading' ? [SHELF[0]] : [];
      return HttpResponse.json({ items: books, total: books.length, offset: 0, limit: 32 });
    }),
    ...handlers
  );
  const screen = await renderApp({ path: '/library?stages=["reading"]' });
  await userEvent.click(screen.getByRole('heading', { name: 'Alpha' }));
  await userEvent.click(screen.getByRole('button', { name: 'Reading' }));
  await userEvent.click(screen.getByRole('menuitem', { name: 'Did not finish' }));
  await expect.element(screen.getByRole('button', { name: 'Did not finish' })).toBeVisible();

  // Back to the same filtered list, which is the one still cached.
  window.history.back();
  await expect.poll(() => window.location.pathname).toBe('/library');
  await expect.element(screen.getByRole('status')).toBeVisible();
});
