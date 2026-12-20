import type { renderApp } from '@tests/harness/renderApp';
import { userEvent } from 'vitest/browser';

type Screen = Awaited<ReturnType<typeof renderApp>>;

export const reviewButton = (screen: Screen) => screen.getByRole('button', { name: /^Review/ });

export const reviewDialog = (screen: Screen) => screen.getByRole('dialog', { name: /^Review/ });

export const showAnswer = async (screen: Screen) => {
  await userEvent.click(screen.getByRole('button', { name: 'Show answer' }));
};

export const ratingButton = (screen: Screen, label: string) =>
  screen.getByRole('button', { name: new RegExp(`^${label}`) });
