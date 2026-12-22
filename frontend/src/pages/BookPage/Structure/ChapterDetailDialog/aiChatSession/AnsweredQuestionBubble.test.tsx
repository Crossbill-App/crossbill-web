import type { CreateQuestionDiscussionResponse } from '@/api/generated/model';
import { aBookDetails, aChapter } from '@tests/fixtures/book';
import { aChapterDigest, aDigestQuestion } from '@tests/fixtures/digest';
import { renderApp } from '@tests/harness/renderApp';
import { afterFrames } from '@tests/harness/settle';
import { settingsWithAi } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

const QUESTION = 'What makes attention a filter?';
const SHORT_ANSWER = 'It gates what is kept.';
const LONG_ANSWER = 'It gates what is kept, and lets the rest fade. '.repeat(30);

/** The question discussion of one answered digest question, opened from its chapter dialog. */
const discussAnswer = async (userAnswer: string) => {
  const chapter = aChapter({ id: 10 });
  const { handlers } = bookApi({
    book: aBookDetails({ chapters: [chapter] }),
    digests: [
      aChapterDigest({
        chapter_id: chapter.id,
        questions: [aDigestQuestion({ question: QUESTION, user_answer: userAnswer })],
      }),
    ],
  });
  const started: CreateQuestionDiscussionResponse = {
    ai_chat_session_id: 7,
    question: QUESTION,
    user_answer: userAnswer,
  };
  worker.use(
    settingsWithAi(true),
    ...handlers,
    http.post('/api/v1/digest-questions/:questionId/discussion-sessions', () =>
      HttpResponse.json(started, { status: 201 })
    )
  );

  const screen = await renderApp({ path: `/book/1/structure?chapterId=${chapter.id}` });
  await userEvent.click(
    screen.getByRole('dialog').getByRole('button', { name: 'Discuss this question' })
  );
  return screen
    .getByRole('dialog', { name: /^Discuss question/ })
    .getByRole('region', { name: 'Question' });
};

test('a long answer is clamped and expands with show more', async () => {
  const answered = await discussAnswer(LONG_ANSWER);

  const showMore = answered.getByRole('button', { name: 'Show more' });
  await expect.element(showMore).toHaveAttribute('aria-expanded', 'false');

  await showMore.click();

  await expect
    .element(answered.getByRole('button', { name: 'Show less' }))
    .toHaveAttribute('aria-expanded', 'true');
});

test('an answer that already fits shows no expand toggle', async () => {
  const answered = await discussAnswer(SHORT_ANSWER);

  await expect.element(answered.getByText(SHORT_ANSWER)).toBeVisible();
  await afterFrames();
  expect(answered.getByRole('button', { name: 'Show more' }).query()).toBeNull();
});
