import type {
  ChapterDigestResponse,
  CreateQuestionDiscussionResponse,
  SendChatMessageRequest,
  SendChatMessageResponse,
} from '@/api/generated/model';
import { aBookDetails, aChapter } from '@tests/fixtures/book';
import { aChapterDigest, aDigestQuestion } from '@tests/fixtures/digest';
import { renderApp } from '@tests/harness/renderApp';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { settingsWithAi } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { aHold } from '@tests/msw/hold';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

const ANSWER_PLACEHOLDER = 'Write your answer...';
const CHAPTER = aChapter({ id: 10, name: 'Attention and memory' });

const THE_FIRST_QUESTION = 'What makes attention a filter?';

/** The chapter dialog with two digest questions, opened straight from the URL. */
const openChapterDialog = async ({ firstAnswer = '' } = {}) => {
  const { handlers, state } = bookApi({
    book: aBookDetails({ chapters: [CHAPTER] }),
    digests: [
      aChapterDigest({
        chapter_id: CHAPTER.id,
        questions: [
          aDigestQuestion({ question: THE_FIRST_QUESTION, user_answer: firstAnswer }),
          aDigestQuestion({ question: 'Where does the spotlight metaphor fail?' }),
        ],
      }),
    ],
  });
  worker.use(settingsWithAi(true), ...handlers);

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  const dialog = screen.getByRole('dialog');
  await expect.element(dialog.getByText(THE_FIRST_QUESTION)).toBeVisible();

  return { screen, dialog, state };
};

/** Saves of the first answer: each attempt is stored if `succeeds` says so, and fails if not. */
const answerSaves = (
  state: ReturnType<typeof bookApi>['state'],
  succeeds: (attempt: number) => boolean | Promise<boolean>
) => {
  const saves = { count: 0 };
  worker.use(
    http.put('/api/v1/chapters/:chapterId/digest/answers', async ({ request }) => {
      saves.count += 1;
      if (!(await succeeds(saves.count))) return new HttpResponse(null, { status: 500 });

      const body = (await request.json()) as { answers: { user_answer: string }[] };
      state.digests[0].questions[0].user_answer = body.answers[0].user_answer;
      return HttpResponse.json(state.digests[0]);
    })
  );
  return saves;
};

test('an answer is saved when the reader leaves the field', async () => {
  const { dialog, state } = await openChapterDialog();

  await userEvent.fill(
    dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first(),
    'It gates what is kept.'
  );
  await userEvent.tab();

  await expect.poll(() => state.digests[0].questions[0].user_answer).toBe('It gates what is kept.');
  await expect
    .element(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first())
    .toHaveValue('It gates what is kept.');
});

test('answering the second question keeps the first answer', async () => {
  const { dialog, state } = await openChapterDialog();
  const fields = dialog.getByPlaceholder(ANSWER_PLACEHOLDER);

  await userEvent.fill(fields.first(), 'It gates what is kept.');
  await userEvent.tab();
  await expect.poll(() => state.digests[0].questions[0].user_answer).toBe('It gates what is kept.');

  await userEvent.fill(fields.last(), 'A spotlight cannot suppress.');
  await userEvent.tab();

  await expect
    .poll(() => state.digests[0].questions[1].user_answer)
    .toBe('A spotlight cannot suppress.');
  expect(state.digests[0].questions[0].user_answer).toBe('It gates what is kept.');
});

test('Escape reverts an answer instead of closing the chapter dialog', async () => {
  const { dialog, state } = await openChapterDialog();

  await userEvent.fill(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first(), 'Half a thought');
  await userEvent.keyboard('{Escape}');

  await expect.element(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first()).toHaveValue('');
  await expect.element(dialog.getByText(THE_FIRST_QUESTION)).toBeVisible();
  expect(state.digests[0].questions[0].user_answer).toBe('');
});

test('a failed save reports the error and keeps the answer on screen', async () => {
  const { screen, dialog } = await openChapterDialog();
  worker.use(
    http.put(
      '/api/v1/chapters/:chapterId/digest/answers',
      () => new HttpResponse(null, { status: 500 })
    )
  );

  await userEvent.fill(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first(), 'Worth keeping.');
  await userEvent.tab();

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect
    .element(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first())
    .toHaveValue('Worth keeping.');
});

test('a failed save can be retried without changing the answer', async () => {
  const { dialog, state } = await openChapterDialog();
  const saves = answerSaves(state, (attempt) => attempt > 1);

  const field = dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first();
  await userEvent.fill(field, 'Worth keeping.');
  await userEvent.tab();
  await expect.poll(() => saves.count).toBe(1);

  await userEvent.click(field);
  await userEvent.tab();

  await expect.poll(() => saves.count).toBe(2);
  await expect.poll(() => state.digests[0].questions[0].user_answer).toBe('Worth keeping.');
});

test.each([
  { failure: 'a failed digest generation', status: 500, says: 'Failed to generate digest' },
  { failure: 'a chapter too short to summarize', status: 400, says: 'too short to summarize' },
])('$failure says so', async ({ status, says }) => {
  const { handlers } = bookApi({ book: aBookDetails({ chapters: [CHAPTER] }) });
  worker.use(
    settingsWithAi(true),
    http.post(
      '/api/v1/chapters/:chapterId/digest/generate',
      () => new HttpResponse(null, { status })
    ),
    ...handlers
  );

  const screen = await renderApp({ path: '/book/1/structure?chapterId=10' });
  const dialog = screen.getByRole('dialog');
  await userEvent.click(dialog.getByRole('button', { name: 'Generate digest' }));

  await expect.element(screen.getByRole('alert').filter({ hasText: says })).toBeVisible();
});

const DISCUSS = 'Discuss this question';
const FIRST_ANSWER = 'It gates what is kept.';
const ASSESS_MESSAGE = 'Assess my answer against the chapter.';

/** The question discussion endpoints, answering from the digests the book API holds. */
const questionDiscussionApi = (digests: () => ChapterDigestResponse[]) => {
  const started: number[] = [];
  const sent: string[] = [];
  worker.use(
    http.post('/api/v1/digest-questions/:questionId/discussion-sessions', ({ params }) => {
      const question = digests()
        .flatMap((digest) => digest.questions)
        .find((candidate) => candidate.id === Number(params.questionId));
      if (!question) return new HttpResponse(null, { status: 404 });
      started.push(question.id);
      return HttpResponse.json(
        {
          ai_chat_session_id: 7,
          question: question.question,
          user_answer: question.user_answer,
        } satisfies CreateQuestionDiscussionResponse,
        { status: 201 }
      );
    }),
    http.post('/api/v1/ai-chat-sessions/:aiChatSessionId/messages', async ({ request }) => {
      sent.push(((await request.json()) as SendChatMessageRequest).message);
      return HttpResponse.json({
        message: 'It names the gate',
        sources: [],
        flashcard_suggestions: [],
        note_suggestions: [],
      } satisfies SendChatMessageResponse);
    })
  );
  return { started, sent };
};

const questionDiscussionDialog = (screen: Awaited<ReturnType<typeof renderApp>>) =>
  screen.getByRole('dialog', { name: /^Discuss question/ });

/** The chapter dialog with its first question answered and the discussion endpoints mocked. */
const openAnsweredQuestion = async () => {
  const opened = await openChapterDialog({ firstAnswer: FIRST_ANSWER });
  return { ...opened, api: questionDiscussionApi(() => opened.state.digests) };
};

const openQuestionDiscussion = async () => {
  const { screen, dialog, state, api } = await openAnsweredQuestion();
  await userEvent.click(dialog.getByRole('button', { name: DISCUSS }));
  return { screen, dialog, discussion: questionDiscussionDialog(screen), api, state };
};

test('only an answered question offers to discuss it', async () => {
  const { dialog } = await openChapterDialog({ firstAnswer: FIRST_ANSWER });

  await expect.element(dialog.getByRole('button', { name: DISCUSS })).toBeVisible();
  expect(dialog.getByRole('button', { name: DISCUSS }).elements()).toHaveLength(1);
});

test('discussing a question opens with it and its answer', async () => {
  const { discussion, api, state } = await openQuestionDiscussion();

  const answered = discussion.getByRole('region', { name: 'Question' });
  await expect.element(answered.getByText(THE_FIRST_QUESTION)).toBeVisible();
  await expect.element(answered.getByText(FIRST_ANSWER)).toBeVisible();
  expect(api.started).toContain(state.digests[0].questions[0].id);
});

test('each open of a question discussion starts one AI Chat Session', async () => {
  const { screen, dialog, discussion, state, api } = await openQuestionDiscussion();
  const questionId = state.digests[0].questions[0].id;

  await expect.element(discussion.getByRole('region', { name: 'Question' })).toBeVisible();
  await afterTheAnswersRender(screen.queryClient);
  expect(api.started).toEqual([questionId]);

  await userEvent.click(discussion.getByRole('button', { name: 'Close dialog' }));
  await expect.element(discussion).not.toBeInTheDocument();
  await userEvent.click(dialog.getByRole('button', { name: DISCUSS }));

  await expect.element(discussion.getByRole('region', { name: 'Question' })).toBeVisible();
  await afterTheAnswersRender(screen.queryClient);
  expect(api.started).toEqual([questionId, questionId]);
});

test('the assess chip sends its message as the user and then goes away', async () => {
  const { discussion, api } = await openQuestionDiscussion();

  await userEvent.click(discussion.getByRole('button', { name: 'Assess my answer' }));

  await expect.poll(() => api.sent).toEqual([ASSESS_MESSAGE]);
  await expect.element(discussion.getByText('It names the gate')).toBeVisible();
  await expect.element(discussion.getByText(ASSESS_MESSAGE)).toBeVisible();
  await expect
    .element(discussion.getByRole('button', { name: 'Assess my answer' }))
    .not.toBeInTheDocument();
});

test('an edited answer is saved before its discussion starts', async () => {
  const { screen, dialog, state, api } = await openAnsweredQuestion();
  const hold = aHold();
  const saves = answerSaves(state, () => hold.released.then(() => true));

  await userEvent.fill(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first(), 'It keeps the gate');
  await userEvent.click(dialog.getByRole('button', { name: DISCUSS }));

  await expect.poll(() => saves.count).toBe(1);
  await afterTheAnswersRender(screen.queryClient, { held: 1 });
  expect(api.started).toEqual([]);

  hold.release();

  const answered = questionDiscussionDialog(screen).getByRole('region', { name: 'Question' });
  await expect.element(answered.getByText('It keeps the gate')).toBeVisible();
  expect(api.started).toContain(state.digests[0].questions[0].id);
});

test('a failed save of the answer leaves its discussion unstarted', async () => {
  const { screen, dialog, state, api } = await openAnsweredQuestion();
  answerSaves(state, () => false);

  await userEvent.fill(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first(), 'It keeps the gate');
  await userEvent.click(dialog.getByRole('button', { name: DISCUSS }));

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await afterTheAnswersRender(screen.queryClient);
  expect(api.started).toEqual([]);
  expect(questionDiscussionDialog(screen).elements()).toHaveLength(0);
});

test('discussing an answer whose save failed saves it again first', async () => {
  const { screen, dialog, state, api } = await openAnsweredQuestion();
  const saves = answerSaves(state, (attempt) => attempt > 1);
  await userEvent.fill(dialog.getByPlaceholder(ANSWER_PLACEHOLDER).first(), 'It keeps the gate');
  await userEvent.tab();
  await expect.element(screen.getByRole('alert')).toBeVisible();

  await userEvent.click(dialog.getByRole('button', { name: DISCUSS }));

  const answered = questionDiscussionDialog(screen).getByRole('region', { name: 'Question' });
  await expect.element(answered.getByText('It keeps the gate')).toBeVisible();
  expect(saves.count).toBe(2);
  expect(api.started).toContain(state.digests[0].questions[0].id);
});
