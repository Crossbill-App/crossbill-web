import type { FeatureFlags } from '@/api/generated/model';
import { aBookDetails, aChapter } from '@tests/fixtures/book';
import { aChapterDigest, aDigestQuestion } from '@tests/fixtures/digest';
import { aNote } from '@tests/fixtures/notes';
import { aDueFlashcard } from '@tests/fixtures/review';
import { openApiRequests } from '@tests/harness/openRequests';
import { renderApp } from '@tests/harness/renderApp';
import { ratingButton, reviewDialog, showAnswer } from '@tests/harness/reviewDialog';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { analyticsApi } from '@tests/msw/analyticsApi';
import { settingsWithFlags } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { reviewApi } from '@tests/msw/reviewApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { configure } from 'vitest-browser-react/pure';
import { userEvent } from 'vitest/browser';

// As src/main.tsx mounts the app: effects run twice on mount, and still record once.
configure({ reactStrictMode: true });

type Screen = Awaited<ReturnType<typeof renderApp>>;

const BOOK_ID = 1;
const CHAPTER = aChapter({ id: 10, name: 'Attention and memory' });
const QUESTION = 'What makes attention a filter?';
const ANSWER = 'It gates what is kept.';
const ANSWER_PLACEHOLDER = 'Write your answer...';
const ASSISTANTS_OPENING = 'What is attention for?';

interface Analytics {
  flags?: Partial<FeatureFlags>;
  consented?: boolean;
}

/** The MSW analytics endpoints, with the AI and analytics feature flags on and consent granted. */
const withAnalytics = ({ flags = {}, consented = true }: Analytics = {}) => {
  const api = analyticsApi({ granted_at: consented ? '2026-12-01T10:00:00Z' : null });
  worker.use(settingsWithFlags({ ai: true, analytics: true, ...flags }), ...api.handlers);
  return api;
};

/** Every request answered, the fire-and-forget Analytics Events among them. */
const afterEveryRequest = async (screen: Screen) => {
  await afterTheAnswersRender(screen.queryClient);
  await expect.poll(openApiRequests).toBe(0);
};

const featureEvents = (api: ReturnType<typeof analyticsApi>) =>
  api.state.events.map(({ event }) => event).filter(({ name }) => name !== 'page_viewed');

interface ChapterDialog {
  withDigest?: boolean;
  savedAnswer?: string;
}

const openChapterDialog = async ({ withDigest = true, savedAnswer = '' }: ChapterDialog = {}) => {
  const digests = withDigest
    ? [
        aChapterDigest({
          chapter_id: CHAPTER.id,
          questions: [aDigestQuestion({ question: QUESTION, user_answer: savedAnswer })],
        }),
      ]
    : [];
  worker.use(
    ...bookApi({ book: aBookDetails({ id: BOOK_ID, chapters: [CHAPTER] }), digests }).handlers,
    http.post('/api/v1/chapters/:chapterId/:kind', () =>
      HttpResponse.json({ ai_chat_session_id: 900, message: ASSISTANTS_OPENING })
    )
  );
  const screen = await renderApp({ path: `/book/${BOOK_ID}/structure?chapterId=${CHAPTER.id}` });
  const dialog = screen.getByRole('dialog');
  await expect.element(dialog.getByRole('heading', { name: CHAPTER.name })).toBeVisible();
  return { screen, dialog };
};

const answerTheQuestion = async (screen: Screen) => {
  await userEvent.fill(screen.getByPlaceholder(ANSWER_PLACEHOLDER), ANSWER);
  await userEvent.tab();
};

const digestOpened = { name: 'chapter_digest_opened', book_id: BOOK_ID, chapter_id: CHAPTER.id };

test('opening a Chapter Digest records one chapter digest opened event', async () => {
  const api = withAnalytics();
  const { screen } = await openChapterDialog();

  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([digestOpened]);
});

test('a Chapter with no Chapter Digest records no chapter digest opened event', async () => {
  const api = withAnalytics();
  const { screen } = await openChapterDialog({ withDigest: false });

  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([]);
});

test('saving a digest answer records one answered event, without the answer', async () => {
  const api = withAnalytics();
  const { screen } = await openChapterDialog();

  await answerTheQuestion(screen);

  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([
    digestOpened,
    { name: 'chapter_digest_question_answered', book_id: BOOK_ID, chapter_id: CHAPTER.id },
  ]);
  expect(JSON.stringify(api.state.events)).not.toContain(ANSWER);
});

test('clearing a digest answer records no answered event', async () => {
  const api = withAnalytics();
  const { screen } = await openChapterDialog({ savedAnswer: ANSWER });

  await userEvent.clear(screen.getByPlaceholder(ANSWER_PLACEHOLDER));
  await userEvent.tab();

  await expect.element(screen.getByText('Saved')).toBeVisible();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([digestOpened]);
});

test('a digest answer that fails to save records no answered event', async () => {
  const api = withAnalytics();
  const { screen } = await openChapterDialog();
  worker.use(
    http.put('/api/v1/chapters/:chapterId/digest/answers', () =>
      HttpResponse.json(null, { status: 500 })
    )
  );

  await answerTheQuestion(screen);

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([digestOpened]);
});

test.each([
  ['Quiz me', 'quiz'],
  ['Discuss the chapter', 'discussion'],
] as const)('%s records one AI Chat Session opened event of its kind', async (button, kind) => {
  const api = withAnalytics();
  const { screen, dialog } = await openChapterDialog();

  await userEvent.click(dialog.getByRole('button', { name: button }));

  await expect.element(screen.getByText(ASSISTANTS_OPENING)).toBeVisible();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([
    digestOpened,
    { name: 'ai_chat_session_opened', book_id: BOOK_ID, chapter_id: CHAPTER.id, kind },
  ]);
});

const openNotesPage = async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({ id: BOOK_ID }),
      notes: [aNote({ id: 100, title: 'Analytical Engine', body: 'A machine that weaves' })],
    }).handlers
  );
  const screen = await renderApp({ path: `/book/${BOOK_ID}/notes` });
  await expect.element(screen.getByRole('heading', { name: 'Analytical Engine' })).toBeVisible();
  return screen;
};

test('adding a Note records one Note editor opened event for a new Note', async () => {
  const api = withAnalytics();
  const screen = await openNotesPage();

  await userEvent.click(screen.getByRole('button', { name: 'Add note' }));

  await expect.element(screen.getByRole('textbox', { name: 'Title' })).toBeVisible();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([
    { name: 'note_editor_opened', book_id: BOOK_ID, note: 'new' },
  ]);
});

test('editing a Note records one Note editor opened event for an existing Note, without its body', async () => {
  const api = withAnalytics();
  const screen = await openNotesPage();

  await userEvent.click(screen.getByRole('button', { name: /Analytical Engine/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Edit note' }));

  await expect
    .element(screen.getByRole('textbox', { name: 'Title' }))
    .toHaveValue('Analytical Engine');
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([
    { name: 'note_editor_opened', book_id: BOOK_ID, note: 'existing' },
  ]);
  expect(JSON.stringify(api.state.events)).not.toContain('weaves');
});

const startReview = async () => {
  worker.use(
    ...reviewApi({
      flashcards: [
        aDueFlashcard({ id: 701, book_id: BOOK_ID, question: 'What is attention' }),
        aDueFlashcard({ id: 702, book_id: BOOK_ID, question: 'What is memory' }),
      ],
    }).handlers,
    ...bookApi({ book: aBookDetails({ id: BOOK_ID }) }).handlers
  );
  const screen = await renderApp({ path: `/book/${BOOK_ID}/flashcards` });
  await userEvent.click(screen.getByRole('button', { name: /^Review/ }));
  await expect.element(screen.getByText('What is attention')).toBeVisible();
  return screen;
};

const rateGood = async (screen: Screen) => {
  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));
};

const reviewOf = (name: 'flashcard_review_opened' | 'flashcard_review_finished') => ({
  name,
  book_id: BOOK_ID,
  review: 'review_page',
});

test('rating the last Due Flashcard records the review opened, then finished', async () => {
  const api = withAnalytics();
  const screen = await startReview();

  await rateGood(screen);
  await expect.element(screen.getByText('What is memory')).toBeVisible();
  await rateGood(screen);

  await expect.element(reviewDialog(screen).getByRole('button', { name: 'Done' })).toBeVisible();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([
    reviewOf('flashcard_review_opened'),
    reviewOf('flashcard_review_finished'),
  ]);
});

test('a last rating that fails and is given again records the review finished once', async () => {
  const api = withAnalytics();
  const screen = await startReview();
  await rateGood(screen);
  await expect.element(screen.getByText('What is memory')).toBeVisible();
  worker.use(
    http.post(
      '/api/v1/flashcards/:flashcardId/reviews',
      () => HttpResponse.json(null, { status: 500 }),
      { once: true }
    )
  );

  await rateGood(screen);
  await expect.element(screen.getByRole('alert')).toBeVisible();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([reviewOf('flashcard_review_opened')]);
  await userEvent.click(ratingButton(screen, 'Good'));

  await expect.element(reviewDialog(screen).getByRole('button', { name: 'Done' })).toBeVisible();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([
    reviewOf('flashcard_review_opened'),
    reviewOf('flashcard_review_finished'),
  ]);
});

test('a review left with Due Flashcards remaining records it opened and not finished', async () => {
  const api = withAnalytics();
  const screen = await startReview();

  await rateGood(screen);
  await expect.element(screen.getByText('What is memory')).toBeVisible();
  await userEvent.click(reviewDialog(screen).getByRole('button', { name: 'Close dialog' }));

  await expect.element(reviewDialog(screen)).not.toBeInTheDocument();
  await afterEveryRequest(screen);
  expect(featureEvents(api)).toEqual([reviewOf('flashcard_review_opened')]);
});

test.each<[string, Analytics]>([
  ['with analytics off for the instance', { flags: { analytics: false } }],
  ['without Analytics Consent', { consented: false }],
])('%s, opening a digest, answering it and starting a quiz send nothing', async (_, analytics) => {
  const api = withAnalytics(analytics);
  const { screen, dialog } = await openChapterDialog();

  await answerTheQuestion(screen);
  await expect.element(screen.getByText('Saved')).toBeVisible();
  await userEvent.click(dialog.getByRole('button', { name: 'Quiz me' }));
  await expect.element(screen.getByText(ASSISTANTS_OPENING)).toBeVisible();

  await afterEveryRequest(screen);
  expect(api.state.events).toEqual([]);
});
