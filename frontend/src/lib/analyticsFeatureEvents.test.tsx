import type { FeatureFlags } from '@/api/generated/model';
import { aReadingActivity, aReadingSummary } from '@tests/fixtures/activity';
import { aBookCard, aBookDetails, aChapter } from '@tests/fixtures/book';
import { aChapterDigest, aDigestQuestion } from '@tests/fixtures/digest';
import { aNote } from '@tests/fixtures/notes';
import { aDueFlashcard } from '@tests/fixtures/review';
import { deleteFromFlashcardDialog } from '@tests/harness/flashcardDialog';
import { renderApp } from '@tests/harness/renderApp';
import { ratingButton, reviewButton, reviewDialog, showAnswer } from '@tests/harness/reviewDialog';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { analyticsApi } from '@tests/msw/analyticsApi';
import { settingsWithFlags } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { libraryApi } from '@tests/msw/libraryApi';
import { reviewApi } from '@tests/msw/reviewApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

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
const recordingAnalytics = ({ flags = {}, consented = true }: Analytics = {}) => {
  const api = analyticsApi({ granted_at: consented ? '2026-12-01T10:00:00Z' : null });
  worker.use(settingsWithFlags({ ai: true, analytics: true, ...flags }), ...api.handlers);
  return api;
};

const featureEvents = (api: ReturnType<typeof analyticsApi>) =>
  api.state.events.map(({ event }) => event).filter(({ name }) => name !== 'page_viewed');

/** Waits for the events to arrive, then for every request, so a later duplicate would show. */
const expectFeatureEvents = async (
  { queryClient }: Screen,
  api: ReturnType<typeof analyticsApi>,
  expected: object[]
) => {
  await expect.poll(() => featureEvents(api)).toEqual(expected);
  await afterTheAnswersRender(queryClient);
  expect(featureEvents(api)).toEqual(expected);
};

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
  const screen = await renderApp({
    path: `/book/${BOOK_ID}/structure?chapterId=${CHAPTER.id}`,
  });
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
  const api = recordingAnalytics();
  const { screen } = await openChapterDialog();

  await expectFeatureEvents(screen, api, [digestOpened]);
});

test('a Chapter with no Chapter Digest records no chapter digest opened event', async () => {
  const api = recordingAnalytics();
  const { screen } = await openChapterDialog({ withDigest: false });

  await expectFeatureEvents(screen, api, []);
});

test('saving a digest answer records one answered event, without the answer', async () => {
  const api = recordingAnalytics();
  const { screen } = await openChapterDialog();

  await answerTheQuestion(screen);

  await expectFeatureEvents(screen, api, [
    digestOpened,
    { name: 'chapter_digest_question_answered', book_id: BOOK_ID, chapter_id: CHAPTER.id },
  ]);
  expect(JSON.stringify(api.state.events)).not.toContain(ANSWER);
});

test('clearing a digest answer records no answered event', async () => {
  const api = recordingAnalytics();
  const { screen } = await openChapterDialog({ savedAnswer: ANSWER });

  await userEvent.clear(screen.getByPlaceholder(ANSWER_PLACEHOLDER));
  await userEvent.tab();

  await expect.element(screen.getByText('Saved')).toBeVisible();
  await expectFeatureEvents(screen, api, [digestOpened]);
});

test('a digest answer that fails to save records no answered event', async () => {
  const api = recordingAnalytics();
  const { screen } = await openChapterDialog();
  worker.use(
    http.put('/api/v1/chapters/:chapterId/digest/answers', () =>
      HttpResponse.json(null, { status: 500 })
    )
  );

  await answerTheQuestion(screen);

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expectFeatureEvents(screen, api, [digestOpened]);
});

test.each([
  ['Quiz me', 'quiz'],
  ['Discuss the chapter', 'discussion'],
] as const)('%s records one AI Chat Session opened event of its kind', async (button, kind) => {
  const api = recordingAnalytics();
  const { screen, dialog } = await openChapterDialog();

  await userEvent.click(dialog.getByRole('button', { name: button }));

  await expect.element(screen.getByText(ASSISTANTS_OPENING)).toBeVisible();
  await expectFeatureEvents(screen, api, [
    digestOpened,
    { name: 'ai_chat_session_opened', book_id: BOOK_ID, chapter_id: CHAPTER.id, kind },
  ]);
});

const GIST_PLACEHOLDER = 'What was this chapter about?';
const A_GIST = 'Attention is a filter, not a spotlight.';
const gistEditorOpened = { name: 'gist_editor_opened', book_id: BOOK_ID, chapter_id: CHAPTER.id };

test('each opening of the gist editor records one gist editor opened event, without the gist', async () => {
  const api = recordingAnalytics();
  const { screen, dialog } = await openChapterDialog();

  await userEvent.fill(dialog.getByPlaceholder(GIST_PLACEHOLDER), A_GIST);
  await userEvent.tab();
  await userEvent.click(dialog.getByRole('button', { name: A_GIST }));

  await expect.element(dialog.getByPlaceholder(GIST_PLACEHOLDER)).toHaveFocus();
  await expectFeatureEvents(screen, api, [digestOpened, gistEditorOpened, gistEditorOpened]);
  expect(JSON.stringify(api.state.events)).not.toContain(A_GIST);
});

test('returning to the window records no new gist editor opening', async () => {
  const api = recordingAnalytics();
  const { screen, dialog } = await openChapterDialog();
  await userEvent.click(dialog.getByPlaceholder(GIST_PLACEHOLDER));
  const field = dialog.getByPlaceholder(GIST_PLACEHOLDER).element();

  // Leaving the window blurs the field but keeps it the active element, and
  // coming back focuses it again.
  field.dispatchEvent(new FocusEvent('focusout', { bubbles: true }));
  field.dispatchEvent(new FocusEvent('focusin', { bubbles: true }));

  await expect.element(dialog.getByPlaceholder(GIST_PLACEHOLDER)).toHaveFocus();
  await expectFeatureEvents(screen, api, [digestOpened, gistEditorOpened]);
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
  const api = recordingAnalytics();
  const screen = await openNotesPage();

  await userEvent.click(screen.getByRole('button', { name: 'Add note' }));

  await expect.element(screen.getByRole('textbox', { name: 'Title' })).toBeVisible();
  await expectFeatureEvents(screen, api, [
    { name: 'note_editor_opened', book_id: BOOK_ID, note: 'new' },
  ]);
});

test('editing a Note records one Note editor opened event for an existing Note, without its body', async () => {
  const api = recordingAnalytics();
  const screen = await openNotesPage();

  await userEvent.click(screen.getByRole('button', { name: /Analytical Engine/ }));
  await userEvent.click(screen.getByRole('button', { name: 'Edit note' }));

  await expect
    .element(screen.getByRole('textbox', { name: 'Title' }))
    .toHaveValue('Analytical Engine');
  await expectFeatureEvents(screen, api, [
    { name: 'note_editor_opened', book_id: BOOK_ID, note: 'existing' },
  ]);
  expect(JSON.stringify(api.state.events)).not.toContain('weaves');
});

const FIRST = aDueFlashcard({ id: 701, book_id: BOOK_ID, question: 'What is attention' });
const SECOND = aDueFlashcard({ id: 702, book_id: BOOK_ID, question: 'What is memory' });

const openFlashcardsPage = async () => {
  const review = reviewApi({ flashcards: [FIRST, SECOND] });
  worker.use(...review.handlers, ...bookApi({ book: aBookDetails({ id: BOOK_ID }) }).handlers);
  const screen = await renderApp({ path: `/book/${BOOK_ID}/flashcards` });
  await expect.element(reviewButton(screen)).toBeVisible();
  return { screen, state: review.state };
};

const startReview = async () => {
  const { screen } = await openFlashcardsPage();
  await userEvent.click(reviewButton(screen));
  await expect.element(screen.getByText(FIRST.question)).toBeVisible();
  return screen;
};

const rateGood = async (screen: Screen) => {
  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));
};

const rateTheFirstOfTwo = async (screen: Screen) => {
  await rateGood(screen);
  await expect.element(screen.getByText(SECOND.question)).toBeVisible();
};

const fromTheFlashcardsPage = (name: 'review_opened' | 'review_finished') => ({
  name,
  opened_from: 'flashcards_page',
  book_id: BOOK_ID,
});

const expectReviewFinished = async (screen: Screen, api: ReturnType<typeof analyticsApi>) => {
  await expect.element(reviewDialog(screen).getByRole('button', { name: 'Done' })).toBeVisible();
  await expectFeatureEvents(screen, api, [
    fromTheFlashcardsPage('review_opened'),
    fromTheFlashcardsPage('review_finished'),
  ]);
};

test.each<[string, (screen: Screen) => Promise<void>]>([
  ['rating', rateGood],
  [
    'suspending',
    async (screen) => {
      await userEvent.click(screen.getByRole('button', { name: 'Suspend' }));
    },
  ],
  [
    'deleting',
    async (screen) => {
      await userEvent.click(screen.getByRole('button', { name: 'Edit', exact: true }));
      await deleteFromFlashcardDialog(screen);
    },
  ],
])('%s the last Due Flashcard records the Review opened, then finished once', async (_, leave) => {
  const api = recordingAnalytics();
  const screen = await startReview();
  await rateTheFirstOfTwo(screen);

  await leave(screen);

  await expectReviewFinished(screen, api);
});

test('a last rating that fails and is given again records the Review finished once', async () => {
  const api = recordingAnalytics();
  const screen = await startReview();
  await rateTheFirstOfTwo(screen);
  worker.use(
    http.post(
      '/api/v1/flashcards/:flashcardId/reviews',
      () => HttpResponse.json(null, { status: 500 }),
      { once: true }
    )
  );

  await rateGood(screen);
  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect.element(screen.getByText(SECOND.question)).toBeVisible();
  await userEvent.click(ratingButton(screen, 'Good'));

  await expectReviewFinished(screen, api);
});

test('a last rating that fails, with the Review then closed, records it opened and not finished', async () => {
  const api = recordingAnalytics();
  const screen = await startReview();
  await rateTheFirstOfTwo(screen);
  worker.use(
    http.post('/api/v1/flashcards/:flashcardId/reviews', () =>
      HttpResponse.json(null, { status: 500 })
    )
  );

  await rateGood(screen);
  await expect.element(screen.getByRole('alert')).toBeVisible();
  await userEvent.click(reviewDialog(screen).getByRole('button', { name: 'Close dialog' }));

  await expect.element(reviewDialog(screen)).not.toBeInTheDocument();
  await expectFeatureEvents(screen, api, [fromTheFlashcardsPage('review_opened')]);
});

test('a Review left with Due Flashcards remaining records it opened and not finished', async () => {
  const api = recordingAnalytics();
  const screen = await startReview();

  await rateTheFirstOfTwo(screen);
  await userEvent.click(reviewDialog(screen).getByRole('button', { name: 'Close dialog' }));

  await expect.element(reviewDialog(screen)).not.toBeInTheDocument();
  await expectFeatureEvents(screen, api, [fromTheFlashcardsPage('review_opened')]);
});

test('a Review opened with no Due Flashcards left records it opened and not finished', async () => {
  const api = recordingAnalytics();
  const { screen, state } = await openFlashcardsPage();
  state.flashcards = [];

  await userEvent.click(reviewButton(screen));

  await expect.element(reviewDialog(screen).getByRole('button', { name: 'Done' })).toBeVisible();
  await expectFeatureEvents(screen, api, [fromTheFlashcardsPage('review_opened')]);
});

test('a Review from the landing page records it opened and finished without a Book', async () => {
  const api = recordingAnalytics();
  worker.use(
    ...reviewApi({ flashcards: [FIRST] }).handlers,
    ...libraryApi([], [aBookCard()], aReadingActivity(), aReadingSummary())
  );
  const screen = await renderApp({ path: '/' });
  const dueForReview = screen.getByRole('region', { name: 'Due for review' });

  await userEvent.click(dueForReview.getByRole('button', { name: 'Start review' }));
  await rateGood(screen);

  await expect.element(reviewDialog(screen).getByRole('button', { name: 'Done' })).toBeVisible();
  const fromTheLandingPage = { opened_from: 'landing_page', book_id: null };
  await expectFeatureEvents(screen, api, [
    { name: 'review_opened', ...fromTheLandingPage },
    { name: 'review_finished', ...fromTheLandingPage },
  ]);
});

test.each<[string, Analytics]>([
  ['with analytics off for the instance', { flags: { analytics: false } }],
  ['without Analytics Consent', { consented: false }],
])(
  '%s, opening a digest, its gist editor, answering and a quiz send nothing',
  async (_, analytics) => {
    const api = recordingAnalytics(analytics);
    const { screen, dialog } = await openChapterDialog();

    await userEvent.click(dialog.getByPlaceholder(GIST_PLACEHOLDER));
    await answerTheQuestion(screen);
    await expect.element(screen.getByText('Saved')).toBeVisible();
    await userEvent.click(dialog.getByRole('button', { name: 'Quiz me' }));
    await expect.element(screen.getByText(ASSISTANTS_OPENING)).toBeVisible();

    await afterTheAnswersRender(screen.queryClient);
    expect(api.state.events).toEqual([]);
  }
);
