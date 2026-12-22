import type { renderApp } from '@tests/harness/renderApp';
import { expect } from 'vitest';
import { userEvent } from 'vitest/browser';

type Screen = Awaited<ReturnType<typeof renderApp>>;

interface FlashcardText {
  question?: string;
  answer?: string;
}

type SuggestedText = Required<FlashcardText>;

export const openFlashcardsTab = async (screen: Screen) => {
  await userEvent.click(screen.getByRole('tab', { name: /^Flashcards/ }));
  return screen.getByRole('tabpanel');
};

export const saveFlashcardDialog = async (
  screen: Screen,
  title: 'New flashcard' | 'Edit flashcard',
  { question, answer }: FlashcardText
) => {
  const dialog = screen.getByRole('dialog', { name: title });
  if (question !== undefined) {
    await userEvent.fill(dialog.getByRole('textbox', { name: 'Question' }), question);
  }
  if (answer !== undefined) {
    await userEvent.fill(dialog.getByRole('textbox', { name: 'Answer' }), answer);
  }
  await userEvent.click(dialog.getByRole('button', { name: 'Save' }));
  await expect.element(dialog).not.toBeInTheDocument();
};

export const deleteFromFlashcardDialog = async (screen: Screen) => {
  const dialog = screen.getByRole('dialog', { name: 'Edit flashcard' });
  await userEvent.click(dialog.getByRole('button', { name: 'Delete', exact: true }));
  await userEvent.click(
    screen.getByRole('alertdialog').getByRole('button', { name: 'Delete', exact: true })
  );
  await expect.element(dialog).not.toBeInTheDocument();
};

/** Expects the tab to hold exactly one flashcard. */
export const expectQuestionEditedInTab = async (screen: Screen, from: string, to: string) => {
  const panel = await openFlashcardsTab(screen);
  await userEvent.click(panel.getByRole('button', { name: 'Edit flashcard' }));
  await saveFlashcardDialog(screen, 'Edit flashcard', { question: to });

  await expect.element(panel.getByRole('button', { name: to })).toBeVisible();
  expect(panel.getByRole('button', { name: from }).elements()).toHaveLength(0);
};

export const suggestFlashcards = async (screen: Screen) => {
  const panel = await openFlashcardsTab(screen);
  await userEvent.click(panel.getByRole('button', { name: 'Suggest flashcards' }));
  return panel;
};

export const expectSuggestionAccepted = async (screen: Screen, question: string) => {
  const panel = await suggestFlashcards(screen);
  await userEvent.click(panel.getByRole('button', { name: 'Accept suggestion' }));
  await expect
    .element(panel.getByRole('button', { name: 'Accept suggestion' }))
    .not.toBeInTheDocument();
  await expect.element(panel.getByRole('button', { name: question })).toBeVisible();
};

/** Opens the first suggestion in the dialog and expects it to hold the suggestion's text. */
export const openFirstSuggestion = async (screen: Screen, { question, answer }: SuggestedText) => {
  await userEvent.click(screen.getByRole('button', { name: 'Edit suggestion' }).first());
  const dialog = screen.getByRole('dialog', { name: 'New flashcard' });
  await expect.element(dialog.getByRole('textbox', { name: 'Question' })).toHaveValue(question);
  await expect.element(dialog.getByRole('textbox', { name: 'Answer' })).toHaveValue(answer);
  return dialog;
};

/** Expects the tab to hold exactly one suggestion. */
export const expectSuggestionSavedFromDialog = async (
  screen: Screen,
  suggestion: SuggestedText,
  changes: FlashcardText
) => {
  const panel = await suggestFlashcards(screen);
  await openFirstSuggestion(screen, suggestion);
  await saveFlashcardDialog(screen, 'New flashcard', changes);

  await expect
    .element(panel.getByRole('button', { name: 'Edit suggestion' }))
    .not.toBeInTheDocument();
  await expect
    .element(panel.getByRole('button', { name: changes.question ?? suggestion.question }))
    .toBeVisible();
};
