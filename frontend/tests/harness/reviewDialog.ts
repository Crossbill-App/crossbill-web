import type { DueFlashcard } from '@/api/generated/model';
import { aBookDetails } from '@tests/fixtures/book';
import { renderApp } from '@tests/harness/renderApp';
import { bookApi } from '@tests/msw/bookApi';
import { reviewApi } from '@tests/msw/reviewApi';
import { worker } from '@tests/msw/worker';
import { userEvent } from 'vitest/browser';

type Screen = Awaited<ReturnType<typeof renderApp>>;

export const reviewButton = (screen: Screen) => screen.getByRole('button', { name: /^Review/ });

export const reviewDialog = (screen: Screen) => screen.getByRole('dialog', { name: /^Review/ });

/** The finished screen's way out of the Review. */
export const doneButton = (screen: Screen) =>
  reviewDialog(screen).getByRole('button', { name: 'Done' });

/** The landing page's section of things to do, which holds the Due Flashcards. */
export const dueSection = (screen: Screen) =>
  screen.getByRole('region', { name: 'Waiting for you' });

export const showAnswer = async (screen: Screen) => {
  await userEvent.click(screen.getByRole('button', { name: 'Show answer' }));
};

export const ratingButton = (screen: Screen, label: string) =>
  screen.getByRole('button', { name: new RegExp(`^${label}`) });

export const rateGood = async (screen: Screen) => {
  await showAnswer(screen);
  await userEvent.click(ratingButton(screen, 'Good'));
};

/** Book 1's flashcards page, over `flashcards` in the review API. */
export const openFlashcardsPage = async (flashcards: DueFlashcard[]) => {
  const api = reviewApi({ flashcards });
  worker.use(...api.handlers, ...bookApi({ book: aBookDetails({ id: 1 }) }).handlers);
  const screen = await renderApp({ path: '/book/1/flashcards' });
  return { screen, state: api.state };
};

export const startReview = async (flashcards: DueFlashcard[]) => {
  const review = await openFlashcardsPage(flashcards);
  await userEvent.click(reviewButton(review.screen));
  return review;
};
