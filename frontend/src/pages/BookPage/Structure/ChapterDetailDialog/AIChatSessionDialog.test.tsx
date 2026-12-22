import type {
  AIChatSessionFlashcardSuggestionItem,
  FlashcardCreateRequest,
  SendChatMessageResponse,
} from '@/api/generated/model';
import { aBookDetails, aChapter, aHighlight } from '@tests/fixtures/book';
import { openFlashcardsTab, saveFlashcardDialog } from '@tests/harness/flashcardDialog';
import { renderApp } from '@tests/harness/renderApp';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { settingsWithAi } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { discussionApi } from '@tests/msw/discussionApi';
import { aHold } from '@tests/msw/hold';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

const HIGHLIGHT = aHighlight({ id: 300, text: 'Gates keep the sheep in.' });
const CHAPTER = aChapter({ id: 10, name: 'Attention and memory', highlights: [HIGHLIGHT] });
const GATE = { question: 'What is a gate?', answer: 'A way in.', highlight_id: null };
const FENCE = { question: 'What is a fence?', answer: 'A way to keep out.', highlight_id: null };
const FIELD = {
  question: 'What is a field?',
  answer: 'What the fence is around.',
  highlight_id: null,
};
const SHEEP = {
  question: 'What keeps the sheep in?',
  answer: 'Gates.',
  highlight_id: HIGHLIGHT.id,
};

const text = ({ question, answer }: AIChatSessionFlashcardSuggestionItem) => ({ question, answer });

const aReply = (overrides: Partial<SendChatMessageResponse> = {}): SendChatMessageResponse => ({
  message: 'Here you go',
  flashcard_suggestions: [],
  ...overrides,
});

/** A discussion of the chapter in which the first message has been answered. */
const discuss = async (...replies: SendChatMessageResponse[]) => {
  const { handlers, state } = bookApi({ book: aBookDetails({ chapters: [CHAPTER] }) });
  worker.use(settingsWithAi(true), ...handlers, ...discussionApi(replies));

  const screen = await renderApp({ path: `/book/1/structure?chapterId=${CHAPTER.id}` });
  await userEvent.click(screen.getByRole('button', { name: 'Discuss the chapter' }));
  const discussion = screen.getByRole('dialog', { name: /^Discussion/ });

  const send = async (message: string) => {
    await userEvent.fill(discussion.getByRole('textbox'), message);
    await userEvent.keyboard('{Enter}');
    await expect.element(discussion.getByText(message)).toBeVisible();
    await afterTheAnswersRender(screen.queryClient);
  };
  await send('Make flashcards of that');

  const card = ({ question }: { question: string }) =>
    discussion.getByRole('listitem').filter({ hasText: question });
  return {
    screen,
    discussion,
    send,
    card,
    state,
    highlightFlashcards: (highlightId: number) =>
      state.book.chapters
        .flatMap(({ highlights }) => highlights)
        .find(({ id }) => id === highlightId)?.flashcards,
    savedFlashcards: () => state.book.book_flashcards ?? [],
  };
};

const discussSuggestions = (...flashcard_suggestions: AIChatSessionFlashcardSuggestionItem[]) =>
  discuss(aReply({ flashcard_suggestions }), aReply({ message: 'Gladly' }));

/** Lets a flashcard through to the book API once `succeeds` agrees, and fails it otherwise. */
const flashcardSaves = (
  succeeds: (request: FlashcardCreateRequest) => boolean | Promise<boolean>
) => {
  const attempted: string[] = [];
  worker.use(
    http.post('/api/v1/books/:bookId/flashcards', async ({ request }) => {
      const body = (await request.clone().json()) as FlashcardCreateRequest;
      attempted.push(body.question);
      return (await succeeds(body)) ? undefined : new HttpResponse(null, { status: 500 });
    })
  );
  return attempted;
};

const ACCEPT = { name: 'Accept suggestion' };
const EDIT = { name: 'Edit suggestion' };
const REJECT = { name: 'Reject suggestion' };
const SAVE_ALL = { name: 'Save all' };

test('an accepted suggestion is marked saved and shows up in the chapter flashcards', async () => {
  const { screen, discussion, card, savedFlashcards } = await discussSuggestions(GATE, FENCE);
  expect(savedFlashcards()).toEqual([]);

  await userEvent.click(card(GATE).getByRole('button', ACCEPT));

  await expect.element(card(GATE).getByText('Saved')).toBeVisible();
  expect(
    card(GATE)
      .getByRole('button', { name: /suggestion$/ })
      .elements()
  ).toHaveLength(0);
  await expect.element(card(FENCE).getByRole('button', ACCEPT)).toBeEnabled();
  expect(savedFlashcards()).toMatchObject([
    { ...text(GATE), chapter_id: CHAPTER.id, origin: 'generated' },
  ]);

  await userEvent.click(discussion.getByRole('button', { name: 'Close dialog' }));
  await expect.element(discussion).not.toBeInTheDocument();
  const tab = await openFlashcardsTab(screen);
  await expect.element(tab.getByRole('button', { name: GATE.question })).toBeVisible();
});

test('a reply without suggestions shows only its text', async () => {
  const { discussion } = await discuss(aReply());

  await expect.element(discussion.getByText('Here you go')).toBeVisible();
  expect(discussion.getByRole('region', { name: 'Suggested flashcards' }).elements()).toEqual([]);
});

test('suggestions that come without a reply text show no empty message', async () => {
  const { discussion, card } = await discuss(
    aReply({ message: '', flashcard_suggestions: [GATE] })
  );

  await expect.element(card(GATE)).toBeVisible();
  expect(discussion.getByRole('button', { name: 'Save as note' }).elements()).toHaveLength(1);
});

test('saving all keeps the ones that failed on offer and reports them once', async () => {
  const { screen, discussion, card, savedFlashcards } = await discussSuggestions(
    GATE,
    FENCE,
    FIELD
  );
  const failing = new Set([FENCE.question, FIELD.question]);
  flashcardSaves(({ question }) => !failing.has(question));

  await userEvent.click(discussion.getByRole('button', SAVE_ALL));

  await expect.element(card(GATE).getByText('Saved')).toBeVisible();
  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'Failed to create 2 flashcards' }))
    .toBeVisible();
  await expect.element(card(FENCE).getByRole('button', ACCEPT)).toBeEnabled();

  failing.clear();
  await userEvent.click(discussion.getByRole('button', SAVE_ALL));

  await expect.element(card(FIELD).getByText('Saved')).toBeVisible();
  await expect.element(card(FENCE).getByText('Saved')).toBeVisible();
  await expect.element(discussion.getByRole('button', SAVE_ALL)).not.toBeInTheDocument();
  expect(savedFlashcards().map(({ question }) => question)).toEqual([
    GATE.question,
    FENCE.question,
    FIELD.question,
  ]);
});

test('a suggestion being saved cannot be saved, edited or rejected again', async () => {
  const { discussion, card } = await discussSuggestions(GATE, FENCE);
  const hold = aHold();
  const attempted = flashcardSaves(() => hold.released.then(() => true));

  await userEvent.click(card(GATE).getByRole('button', ACCEPT));

  for (const action of [ACCEPT, EDIT, REJECT]) {
    await expect.element(card(GATE).getByRole('button', action)).toBeDisabled();
    await expect.element(card(FENCE).getByRole('button', action)).toBeEnabled();
  }
  await expect.element(discussion.getByRole('button', SAVE_ALL)).toBeDisabled();

  hold.release();

  await expect.element(card(GATE).getByText('Saved')).toBeVisible();
  expect(attempted).toEqual([GATE.question]);
});

test('an edited suggestion shows the text it was saved with, also after later messages', async () => {
  const { screen, discussion, send, card, savedFlashcards } = await discussSuggestions(GATE, FENCE);
  const edited = { question: 'What is a gate for?' };

  await userEvent.click(card(GATE).getByRole('button', EDIT));
  await saveFlashcardDialog(screen, 'New flashcard', edited);
  await expect.element(card(edited).getByText('Saved')).toBeVisible();
  await expect.element(card(edited).getByRole('button', { name: edited.question })).toHaveFocus();
  await userEvent.click(card(FENCE).getByRole('button', ACCEPT));
  await expect.element(card(FENCE).getByText('Saved')).toBeVisible();
  await send('Tell me more');

  await expect.element(discussion.getByText('Gladly')).toBeVisible();
  await expect.element(card(edited).getByText('Saved')).toBeVisible();
  await expect.element(card(FENCE).getByText('Saved')).toBeVisible();
  expect(savedFlashcards()).toMatchObject([
    { ...text(GATE), ...edited, origin: 'manual' },
    { ...text(FENCE), origin: 'generated' },
  ]);
});

test('a rejected suggestion goes away and leaves the keyboard on the next one', async () => {
  const { discussion, card, savedFlashcards } = await discussSuggestions(GATE, FENCE);

  await userEvent.click(card(GATE).getByRole('button', REJECT));

  await expect.element(card(GATE)).not.toBeInTheDocument();
  await expect.element(card(FENCE).getByRole('button', { name: FENCE.question })).toHaveFocus();

  await userEvent.click(card(FENCE).getByRole('button', REJECT));

  await expect
    .element(discussion.getByRole('region', { name: 'Suggested flashcards' }))
    .not.toBeInTheDocument();
  expect(discussion.element().contains(document.activeElement)).toBe(true);
  expect(savedFlashcards()).toEqual([]);
});

test('a suggestion made from a highlight shows its passage and is saved to it', async () => {
  const { screen, discussion, card, highlightFlashcards, savedFlashcards } =
    await discussSuggestions(SHEEP, GATE);
  await userEvent.click(card(SHEEP).getByRole('button', { name: SHEEP.question }));
  await expect.element(card(SHEEP).getByText(HIGHLIGHT.text)).toBeVisible();

  await userEvent.click(discussion.getByRole('button', SAVE_ALL));

  await expect.element(card(SHEEP).getByText('Saved')).toBeVisible();
  await expect.element(card(GATE).getByText('Saved')).toBeVisible();
  expect(highlightFlashcards(HIGHLIGHT.id)).toMatchObject([
    { question: SHEEP.question, answer: SHEEP.answer, origin: 'generated' },
  ]);
  expect(savedFlashcards()).toMatchObject([{ question: GATE.question, chapter_id: CHAPTER.id }]);

  await userEvent.click(discussion.getByRole('button', { name: 'Close dialog' }));
  await expect.element(discussion).not.toBeInTheDocument();
  const tab = await openFlashcardsTab(screen);
  await expect.element(tab.getByRole('button', { name: SHEEP.question })).toBeVisible();
});

test('an edited suggestion made from a highlight is saved to it', async () => {
  const { screen, card, highlightFlashcards, savedFlashcards } = await discussSuggestions(SHEEP);
  const edited = { question: 'What holds the sheep?' };

  await userEvent.click(card(SHEEP).getByRole('button', EDIT));
  await expect
    .element(screen.getByRole('dialog', { name: 'New flashcard' }).getByText(HIGHLIGHT.text))
    .toBeVisible();
  await saveFlashcardDialog(screen, 'New flashcard', edited);

  await expect.element(card(edited).getByText('Saved')).toBeVisible();
  expect(highlightFlashcards(HIGHLIGHT.id)).toMatchObject([{ ...edited, origin: 'manual' }]);
  expect(savedFlashcards()).toEqual([]);
});

test('a suggestion made from a highlight newer than the page is saved to that highlight', async () => {
  const newer = aHighlight({ id: 301, text: 'Sheep jump low fences.' });
  const suggestion = { ...FENCE, highlight_id: newer.id };
  const { card, state, highlightFlashcards, savedFlashcards } =
    await discussSuggestions(suggestion);
  state.book = {
    ...state.book,
    chapters: [{ ...CHAPTER, highlights: [HIGHLIGHT, newer] }],
  };
  await userEvent.click(card(suggestion).getByRole('button', { name: suggestion.question }));
  await expect.element(card(suggestion).getByText('From a highlight')).toBeVisible();

  await userEvent.click(card(suggestion).getByRole('button', ACCEPT));

  await expect.element(card(suggestion).getByText('Saved')).toBeVisible();
  expect(highlightFlashcards(newer.id)).toMatchObject([{ question: suggestion.question }]);
  expect(savedFlashcards()).toEqual([]);
  await expect.element(card(suggestion).getByText(newer.text)).toBeVisible();
});
