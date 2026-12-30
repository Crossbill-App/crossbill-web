/// <reference types="@vitest/browser-playwright" />
import type { DueFlashcard, FlashcardReviewRequestRating } from '@/api/generated/model';
import { aDueFlashcard } from '@tests/fixtures/review';
import { deleteFromFlashcardDialog, saveFlashcardDialog } from '@tests/harness/flashcardDialog';
import { renderApp } from '@tests/harness/renderApp';
import {
  doneButton,
  openFlashcardsPage,
  ratingButton,
  reviewButton,
  reviewDialog,
  showAnswer,
  startReview,
} from '@tests/harness/reviewDialog';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { atCompactViewport } from '@tests/harness/viewport';
import { failingFlashcardReviews } from '@tests/msw/reviewApi';
import { worker } from '@tests/msw/worker';
import { range } from 'lodash';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { cdp, userEvent } from 'vitest/browser';

type Screen = Awaited<ReturnType<typeof renderApp>>;

const FIRST = aDueFlashcard({ id: 701, question: 'What is attention', answer: 'A filter' });
const SECOND = aDueFlashcard({ id: 702, question: 'What is memory', answer: 'A store' });

const flashcardsNumbered = (count: number, overrides: Partial<DueFlashcard> = {}) =>
  range(count).map((index) =>
    aDueFlashcard({
      id: 1000 + index,
      question: `Question ${index + 1}`,
      answer: `Answer ${index + 1}`,
      ...overrides,
    })
  );

const expectFlashcardShown = async (screen: Screen, flashcard: DueFlashcard) => {
  await expect.element(screen.getByText(flashcard.question)).toBeVisible();
};

const expectAllCaughtUp = async (screen: Screen) => {
  await expect.element(reviewDialog(screen).getByRole('status')).toBeVisible();
};

const expectAlertRaised = async (screen: Screen) => {
  await expect.element(screen.getByRole('alert')).toBeVisible();
};

test.each<[string, FlashcardReviewRequestRating]>([
  ['Again', 'again'],
  ['Hard', 'hard'],
  ['Good', 'good'],
  ['Easy', 'easy'],
])('%s sends its rating and shows the next flashcard', async (label, rating) => {
  const { screen, state } = await startReview([FIRST, SECOND]);
  await expectFlashcardShown(screen, FIRST);
  await expect.element(screen.getByText('1 of 2')).toBeVisible();

  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, label));

  await expectFlashcardShown(screen, SECOND);
  await expect.element(screen.getByText('2 of 2')).toBeVisible();
  await expect.poll(() => state.reviews).toEqual([{ flashcardId: FIRST.id, rating }]);
});

test('each rating shows when the flashcard would be due again', async () => {
  const { screen } = await startReview([FIRST]);

  await showAnswer(screen);

  for (const name of ['Again 8h', 'Hard 1d', 'Good 3d', 'Easy 2mo']) {
    await expect.element(screen.getByRole('button', { name })).toBeVisible();
  }
});

test('the answer and its source stay hidden until shown', async () => {
  const { screen } = await startReview([FIRST]);
  await expectFlashcardShown(screen, FIRST);
  await expect
    .element(reviewDialog(screen).getByText(FIRST.book_title, { exact: false }))
    .toBeVisible();
  expect(screen.getByText(FIRST.answer).elements()).toHaveLength(0);
  expect(screen.getByText(FIRST.highlight_text ?? '').elements()).toHaveLength(0);

  await showAnswer(screen);

  await expect.element(screen.getByText(FIRST.answer)).toBeVisible();
  await expect.element(screen.getByText(FIRST.highlight_text ?? '')).toBeVisible();
});

test.each([
  ['Space', ' '],
  ['Enter', '{Enter}'],
])('%s shows the answer', async (_name, key) => {
  const { screen } = await startReview([FIRST]);
  await expectFlashcardShown(screen, FIRST);

  await userEvent.keyboard(key);

  await expect.element(screen.getByText(FIRST.answer)).toBeVisible();
});

test('keys 1 to 4 rate a shown answer as again, hard, good and easy', async () => {
  const flashcards = flashcardsNumbered(4);
  const { screen, state } = await startReview(flashcards);

  for (const [index, key] of ['1', '2', '3', '4'].entries()) {
    await expectFlashcardShown(screen, flashcards[index]);
    await userEvent.keyboard(' ');
    await expect.element(screen.getByText(flashcards[index].answer)).toBeVisible();
    await userEvent.keyboard(key);
  }

  await expectAllCaughtUp(screen);
  await expect
    .poll(() => state.reviews.map((review) => review.rating))
    .toEqual(['again', 'hard', 'good', 'easy']);
});

const revealKeyHint = (screen: Screen) => reviewDialog(screen).getByText(/Space or Enter/);
const ratingKeyHint = (screen: Screen) => reviewDialog(screen).getByText('1–4: Again to Easy');

const expectTheKeyHintToFollowTheAnswer = async () => {
  const { screen } = await startReview([FIRST]);
  const suspend = screen.getByRole('button', { name: 'Suspend' });
  const edit = screen.getByRole('button', { name: 'Edit', exact: true });
  const actionsRow = () => ({
    editLeft: Math.round(edit.element().getBoundingClientRect().left),
    suspendLeft: Math.round(suspend.element().getBoundingClientRect().left),
    height: suspend.element().parentElement?.offsetHeight,
  });
  await expect.element(revealKeyHint(screen)).toBeVisible();
  const beforeTheAnswer = actionsRow();

  await showAnswer(screen);

  await expect.element(ratingKeyHint(screen)).toBeVisible();
  await expect.element(revealKeyHint(screen)).not.toBeInTheDocument();
  expect(actionsRow()).toEqual(beforeTheAnswer);
};

test('the key hint changes with the answer and leaves Edit and Suspend in place', async () => {
  await expectTheKeyHintToFollowTheAnswer();
});

test('the key hint changes with the answer and leaves Edit and Suspend in place in a narrow window', async () => {
  await atCompactViewport(() => expectTheKeyHintToFollowTheAnswer());
});

const withACoarsePointer = async (fn: () => Promise<void>) => {
  await cdp().send('Emulation.setTouchEmulationEnabled', { enabled: true });
  try {
    await fn();
  } finally {
    await cdp().send('Emulation.setTouchEmulationEnabled', { enabled: false });
  }
};

test('a touch device shows no key hint', async () => {
  await withACoarsePointer(async () => {
    await expect.poll(() => window.matchMedia('(pointer: coarse)').matches).toBe(true);
    const { screen } = await startReview([FIRST]);
    await expectFlashcardShown(screen, FIRST);
    await expect.element(revealKeyHint(screen)).not.toBeVisible();

    await showAnswer(screen);

    await expect.element(ratingKeyHint(screen)).not.toBeVisible();
  });
});

test('the buttons stay where they are when a shorter flashcard follows', async () => {
  const long = aDueFlashcard({
    id: 704,
    question: 'What is reading',
    answer: 'An art. '.repeat(90),
  });
  const { screen } = await startReview([long, SECOND]);
  await expectFlashcardShown(screen, long);
  const buttonsBelow = (flashcard: DueFlashcard) => {
    const question = screen.getByText(flashcard.question).element().getBoundingClientRect();
    const suspend = screen.getByRole('button', { name: 'Suspend' }).element();
    return Math.round(suspend.getBoundingClientRect().bottom - question.top);
  };
  const beforeTheAnswer = buttonsBelow(long);
  await showAnswer(screen);
  await expect.poll(() => buttonsBelow(long)).toBeGreaterThan(beforeTheAnswer);
  const withTheAnswer = buttonsBelow(long);

  await userEvent.click(ratingButton(screen, 'Good'));
  await expectFlashcardShown(screen, SECOND);

  await expect.poll(() => buttonsBelow(SECOND)).toBe(withTheAnswer);
});

test('a rating key does nothing before the answer is shown', async () => {
  const { screen, state } = await startReview([FIRST, SECOND]);
  await expectFlashcardShown(screen, FIRST);

  await userEvent.keyboard('3');
  await afterTheAnswersRender(screen.queryClient);

  await expectFlashcardShown(screen, FIRST);
  expect(state.reviews).toEqual([]);
});

test('a rating that fails to save keeps the flashcard on screen', async () => {
  const { screen } = await startReview([FIRST, SECOND]);
  worker.use(failingFlashcardReviews(500));
  await expectFlashcardShown(screen, FIRST);

  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));

  await expectAlertRaised(screen);
  await expectFlashcardShown(screen, FIRST);
  await expect.element(screen.getByText('1 of 2')).toBeVisible();
});

test('a flashcard that left review elsewhere leaves the queue when rated', async () => {
  const { screen } = await startReview([FIRST, SECOND]);
  worker.use(failingFlashcardReviews(409));
  await expectFlashcardShown(screen, FIRST);

  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));

  await expectAlertRaised(screen);
  await expectFlashcardShown(screen, SECOND);
});

test('a flashcard suspended elsewhere leaves the queue when the list is fetched again', async () => {
  const third = aDueFlashcard({ id: 703, question: 'What is a habit', answer: 'A loop' });
  const { screen, state } = await startReview([FIRST, SECOND, third]);
  await expectFlashcardShown(screen, FIRST);
  await expect.element(screen.getByText('1 of 3')).toBeVisible();
  state.flashcards = state.flashcards.map((flashcard) =>
    flashcard.id === SECOND.id ? { ...flashcard, status: 'suspended' } : flashcard
  );

  await userEvent.click(screen.getByRole('button', { name: 'Edit', exact: true }));
  await saveFlashcardDialog(screen, 'Edit flashcard', { question: 'What does attention do' });
  await expect.element(screen.getByText('1 of 2')).toBeVisible();
  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));

  await expectFlashcardShown(screen, third);
  await expect.element(screen.getByText('2 of 2')).toBeVisible();
});

const suspendTheFirstOfTwo = async () => {
  const review = await startReview([FIRST, SECOND]);
  await expectFlashcardShown(review.screen, FIRST);
  await userEvent.click(review.screen.getByRole('button', { name: 'Suspend' }));
  await expectFlashcardShown(review.screen, SECOND);
  return review;
};

test('suspending moves on, and undo puts the flashcard back', async () => {
  const { screen, state } = await suspendTheFirstOfTwo();
  await expect.poll(() => state.flashcards[0].status).toBe('suspended');

  await userEvent.click(screen.getByRole('button', { name: 'Undo' }));

  await expectFlashcardShown(screen, FIRST);
  await expect.element(screen.getByText('1 of 2')).toBeVisible();
  await expect.poll(() => state.flashcards[0].status).toBe('active');
});

test('Space after suspending with the mouse shows the next answer', async () => {
  const { screen, state } = await suspendTheFirstOfTwo();

  await userEvent.keyboard(' ');

  await expect.element(screen.getByText(SECOND.answer)).toBeVisible();
  await expect
    .poll(() => state.flashcards.map((flashcard) => flashcard.status))
    .toEqual(['suspended', 'active']);
});

test('editing keeps the flashcard on screen, unrated', async () => {
  const { screen, state } = await startReview([FIRST, SECOND]);
  await expectFlashcardShown(screen, FIRST);
  await showAnswer(screen);

  await userEvent.click(screen.getByRole('button', { name: 'Edit', exact: true }));
  await saveFlashcardDialog(screen, 'Edit flashcard', { question: 'What does attention do' });

  await expect.element(screen.getByText('What does attention do')).toBeVisible();
  await expect.element(screen.getByText(FIRST.answer)).toBeVisible();
  await expect.element(screen.getByText('1 of 2')).toBeVisible();
  expect(state.reviews).toEqual([]);
});

test('deleting from the edit dialog moves on to the next flashcard', async () => {
  const { screen, state } = await startReview([FIRST, SECOND]);
  await expectFlashcardShown(screen, FIRST);

  await userEvent.click(screen.getByRole('button', { name: 'Edit', exact: true }));
  await deleteFromFlashcardDialog(screen);

  await expectFlashcardShown(screen, SECOND);
  await expect.element(screen.getByText('2 of 2')).toBeVisible();
  await expect.poll(() => state.flashcards.map((flashcard) => flashcard.id)).toEqual([SECOND.id]);
  expect(state.reviews).toEqual([]);
});

test('the Review action is hidden when nothing is due', async () => {
  const { screen } = await openFlashcardsPage([]);
  await expect.element(screen.getByRole('button', { name: 'New flashcard' })).toBeVisible();
  await afterTheAnswersRender(screen.queryClient);

  expect(reviewButton(screen).elements()).toHaveLength(0);
});

test('closing the review updates the due count on the Review action', async () => {
  const { screen } = await startReview([FIRST, SECOND]);
  await expectFlashcardShown(screen, FIRST);

  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));
  await expectFlashcardShown(screen, SECOND);
  await userEvent.click(reviewDialog(screen).getByRole('button', { name: 'Close dialog' }));

  await expect.element(reviewDialog(screen)).not.toBeInTheDocument();
  await expect.element(screen.getByRole('button', { name: 'Review (1)' })).toBeVisible();
});

test('rating the last flashcard shows the done state, and Done closes the review', async () => {
  const { screen } = await startReview([FIRST]);
  await expectFlashcardShown(screen, FIRST);
  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));
  await expectAllCaughtUp(screen);

  await userEvent.click(doneButton(screen));

  await expect.element(reviewDialog(screen)).not.toBeInTheDocument();
  await expect.element(reviewButton(screen)).not.toBeInTheDocument();
});

const finishedRatings = (screen: Screen) =>
  reviewDialog(screen).getByRole('list', { name: 'Your ratings' });

const expectTally = async (screen: Screen, tally: string[]) => {
  await expect
    .poll(() =>
      finishedRatings(screen)
        .getByRole('listitem')
        .elements()
        .map((item) => item.textContent)
    )
    .toEqual(tally);
};

test('the finished review counts how often each rating was given', async () => {
  const flashcards = flashcardsNumbered(3);
  const { screen } = await startReview(flashcards);

  for (const [index, key] of ['3', '1', '3'].entries()) {
    await expectFlashcardShown(screen, flashcards[index]);
    await userEvent.keyboard(' ');
    await userEvent.keyboard(key);
  }

  await expectTally(screen, ['1Again', '0Hard', '2Good', '0Easy']);
});

test('a rating that fails to save is not counted in the finished review', async () => {
  const { screen } = await startReview([FIRST, SECOND]);
  worker.use(failingFlashcardReviews(409, { once: true }));
  await expectFlashcardShown(screen, FIRST);
  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Easy'));
  await expectAlertRaised(screen);

  await expectFlashcardShown(screen, SECOND);
  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));

  await expectTally(screen, ['0Again', '0Hard', '1Good', '0Easy']);
});

test('a review that ends with no flashcard rated shows no ratings', async () => {
  const { screen } = await startReview([FIRST]);
  await expectFlashcardShown(screen, FIRST);

  await userEvent.click(screen.getByRole('button', { name: 'Suspend' }));

  await expectAllCaughtUp(screen);
  expect(finishedRatings(screen).elements()).toHaveLength(0);
});

test("a book's Review action reviews only that book", async () => {
  const otherBook = aDueFlashcard({ id: 801, book_id: 2, question: 'What is a map' });
  const { screen, state } = await startReview([otherBook, FIRST]);
  await expectFlashcardShown(screen, FIRST);
  await expect.element(screen.getByText('1 of 1')).toBeVisible();

  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));

  await expectAllCaughtUp(screen);
  expect(state.dueListRequests.every((request) => request.bookId === 1)).toBe(true);
  await expect.poll(() => state.reviews.map((review) => review.flashcardId)).toEqual([FIRST.id]);
});

test('a queue longer than a page loads the rest before it runs out', async () => {
  const flashcards = flashcardsNumbered(53);
  const { screen, state } = await startReview(flashcards);
  await expect.element(screen.getByText('1 of 53')).toBeVisible();

  for (const flashcard of flashcards) {
    await expectFlashcardShown(screen, flashcard);
    await userEvent.keyboard(' ');
    await userEvent.keyboard('3');
  }

  await expectAllCaughtUp(screen);
  await expect.poll(() => state.reviews).toHaveLength(53);
  expect(state.dueListRequests.filter((request) => request.limit === 50).length).toBeGreaterThan(1);
});

test('a page that fails to load near the end can be tried again', async () => {
  const flashcards = flashcardsNumbered(53);
  const { screen } = await startReview(flashcards);
  await expectFlashcardShown(screen, flashcards[0]);
  let failing = true;
  worker.use(
    http.get('/api/v1/flashcards/due', () =>
      failing ? HttpResponse.json(null, { status: 500 }) : undefined
    )
  );

  for (const flashcard of flashcards.slice(0, 50)) {
    await expectFlashcardShown(screen, flashcard);
    await userEvent.keyboard(' ');
    await userEvent.keyboard('3');
  }

  await expectAlertRaised(screen);
  expect(screen.getByRole('status').elements()).toHaveLength(0);

  failing = false;
  await userEvent.click(screen.getByRole('button', { name: 'Try again' }));

  await expectFlashcardShown(screen, flashcards[50]);
});
