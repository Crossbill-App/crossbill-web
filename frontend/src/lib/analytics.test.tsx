import { aTokenResponse } from '@tests/fixtures/auth';
import { aBookDetails } from '@tests/fixtures/book';
import { renderApp } from '@tests/harness/renderApp';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { atCompactViewport } from '@tests/harness/viewport';
import { analyticsApi } from '@tests/msw/analyticsApi';
import { settingsWithAnalytics } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { libraryApi } from '@tests/msw/libraryApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { page, userEvent } from 'vitest/browser';

const GRANTED_AT = '2026-12-01T10:00:00Z';
const BOOK_ID = 42;

const withAnalytics = (api: ReturnType<typeof analyticsApi>, enabled = true) => {
  worker.use(
    settingsWithAnalytics(enabled),
    ...bookApi({ book: aBookDetails({ id: BOOK_ID }) }).handlers,
    ...api.handlers
  );
  return api;
};

const pageViewed = (route: string, bookId: number | null = null) => ({
  name: 'page_viewed',
  route,
  book_id: bookId,
});

const routesRecorded = (api: ReturnType<typeof analyticsApi>) =>
  api.state.events.flatMap(({ event }) => (event.name === 'page_viewed' ? [event.route] : []));

const FLASHCARDS = {
  to: '/book/$bookId/flashcards',
  params: { bookId: String(BOOK_ID) },
} as const;

/** The book's flashcards page, opened with consent granted and its event in. */
const openFlashcards = async (options?: { recordingFails: boolean }) => {
  const api = withAnalytics(analyticsApi({ granted_at: GRANTED_AT }, options));
  const screen = await renderApp({ path: `/book/${BOOK_ID}/flashcards` });
  await expect.poll(() => api.state.events).toHaveLength(1);
  return { api, screen };
};

const goToSettings = async (screen: Awaited<ReturnType<typeof renderApp>>) => {
  await screen.router.navigate({ to: '/settings' });
  await expect.element(page.getByRole('heading', { name: 'Settings' })).toBeVisible();
};

test('opening a book page records one page viewed event with its route template, Book and screen', async () => {
  const { api, screen } = await openFlashcards();

  await afterTheAnswersRender(screen.queryClient);
  expect(api.state.events).toEqual([
    {
      event: pageViewed('/book/$bookId/flashcards', BOOK_ID),
      form_factor: 'desktop',
      viewport: { width: 1440, height: 900 },
    },
  ]);
});

test('a page viewed event on a phone-sized window says so', async () => {
  const api = withAnalytics(analyticsApi({ granted_at: GRANTED_AT }));

  await atCompactViewport(async () => {
    await renderApp({ path: '/settings' });

    await expect.poll(() => api.state.events).toHaveLength(1);
    expect(api.state.events[0]).toEqual({
      event: pageViewed('/settings'),
      form_factor: 'phone',
      viewport: { width: 400, height: 800 },
    });
  });
});

test('a change of search parameters alone records nothing', async () => {
  const { api, screen } = await openFlashcards();

  await screen.router.navigate({ ...FLASHCARDS, search: { queryText: 'attention' } });
  await goToSettings(screen);

  await expect.poll(() => routesRecorded(api)).toEqual(['/book/$bookId/flashcards', '/settings']);
});

test('without consent nothing is recorded, and granting it records from the next page on', async () => {
  const api = withAnalytics(analyticsApi());
  const screen = await renderApp({ path: '/settings' });

  await userEvent.click(page.getByRole('switch', { name: /analytics/i }));
  await expect.element(page.getByRole('switch', { name: /analytics/i })).toBeChecked();
  await screen.router.navigate(FLASHCARDS);

  await expect.poll(() => routesRecorded(api)).toEqual(['/book/$bookId/flashcards']);
});

test('with analytics off for the instance nothing is asked or sent', async () => {
  const api = withAnalytics(analyticsApi({ granted_at: GRANTED_AT }), false);
  const screen = await renderApp({ path: `/book/${BOOK_ID}/flashcards` });

  await goToSettings(screen);
  await afterTheAnswersRender(screen.queryClient);

  expect(api.state.consentReads).toBe(0);
  expect(api.state.events).toEqual([]);
});

test('a failing analytics endpoint leaves navigation working and reaches no one', async () => {
  const unhandled: unknown[] = [];
  const keepUnhandled = (event: PromiseRejectionEvent) => unhandled.push(event.reason);
  window.addEventListener('unhandledrejection', keepUnhandled);
  try {
    const { api, screen } = await openFlashcards({ recordingFails: true });

    await goToSettings(screen);

    await expect.poll(() => api.state.events).toHaveLength(2);
    await afterTheAnswersRender(screen.queryClient);
    expect(unhandled).toEqual([]);
    expect(page.getByRole('alert').elements()).toHaveLength(0);
  } finally {
    window.removeEventListener('unhandledrejection', keepUnhandled);
  }
});

test('signing in records the page signed in to, not the sign-in page', async () => {
  const api = withAnalytics(analyticsApi({ granted_at: GRANTED_AT }));
  worker.use(
    http.post('/api/v1/auth/refresh', () => new HttpResponse(null, { status: 401 })),
    http.post('/api/v1/auth/login', () => HttpResponse.json(aTokenResponse())),
    ...libraryApi([])
  );
  await renderApp({ path: '/login' });

  await userEvent.fill(page.getByRole('textbox', { name: 'Email' }), 'reader@example.com');
  await userEvent.fill(page.getByLabelText('Password'), 'a-password');
  await userEvent.click(page.getByRole('button', { name: 'Sign in' }));

  // The event waits on the whole sign-in: the login, the navigation, the
  // landing page's load, the consent read and the post. On CI that has run
  // past the default second.
  await expect.poll(() => routesRecorded(api), { timeout: 5_000 }).toEqual(['/']);
});
