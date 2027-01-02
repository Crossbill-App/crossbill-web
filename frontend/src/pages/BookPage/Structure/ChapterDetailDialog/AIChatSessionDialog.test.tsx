import type {
  AIChatSessionFlashcardSuggestionItem,
  AIChatSessionNoteSuggestionItem,
  CitedBookText,
  CitedDigest,
  CitedHighlight,
  CitedNote,
  FlashcardCreateRequest,
  SendChatMessageResponse,
} from '@/api/generated/model';
import { aBookDetails, aChapter, aHighlight } from '@tests/fixtures/book';
import { fakeTheClock } from '@tests/harness/fakeClock';
import { openFlashcardsTab, saveFlashcardDialog } from '@tests/harness/flashcardDialog';
import { renderApp } from '@tests/harness/renderApp';
import { afterFrames, afterTheAnswersRender, framesUntilStill } from '@tests/harness/settle';
import { atCompactViewport } from '@tests/harness/viewport';
import { aiChatSessionApi } from '@tests/msw/aiChatSessionApi';
import { settingsWithAi } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { aHold } from '@tests/msw/hold';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test, vi } from 'vitest';
import { userEvent, type Locator } from 'vitest/browser';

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

const GATE_NOTE = {
  title: 'Gate',
  body: 'A **way in**, or out.',
  kind: 'term',
  highlight_ids: [HIGHLIGHT.id],
} satisfies AIChatSessionNoteSuggestionItem;
const FENCE_NOTE = {
  title: 'Fence',
  body: 'It keeps the rest out.',
  kind: 'concept',
  highlight_ids: [],
} satisfies AIChatSessionNoteSuggestionItem;

const text = ({ question, answer }: AIChatSessionFlashcardSuggestionItem) => ({ question, answer });

const aReply = (overrides: Partial<SendChatMessageResponse> = {}): SendChatMessageResponse => ({
  message: 'Here you go',
  sources: [],
  flashcard_suggestions: [],
  note_suggestions: [],
  ...overrides,
});

const OPENED_WITH = { discussion: 'Discuss the chapter', quiz: 'Quiz me' };

/** An AI Chat Session about the chapter in which the first message has been answered. */
const converse = async (kind: keyof typeof OPENED_WITH, replies: SendChatMessageResponse[]) => {
  const { handlers, state } = bookApi({ book: aBookDetails({ chapters: [CHAPTER] }) });
  worker.use(settingsWithAi(true), ...handlers, ...aiChatSessionApi(kind, replies));

  const screen = await renderApp({ path: `/book/1/structure?chapterId=${CHAPTER.id}` });
  await userEvent.click(screen.getByRole('button', { name: OPENED_WITH[kind] }));
  const dialog = screen.getByRole('dialog', { name: new RegExp(`^${kind}:`, 'i') });

  const send = async (message: string) => {
    await userEvent.fill(dialog.getByRole('textbox'), message);
    await userEvent.keyboard('{Enter}');
    await expect.element(dialog.getByText(message)).toBeVisible();
    await afterTheAnswersRender(screen.queryClient);
  };
  await send('Make flashcards of that');

  const card = ({ question }: { question: string }) =>
    dialog.getByRole('listitem').filter({ hasText: question });
  const noteCard = ({ title }: { title: string }) =>
    dialog
      .getByRole('region', { name: 'Suggested notes' })
      .getByRole('listitem')
      .filter({ hasText: title });
  const accept = async (suggestion: { question: string }) => {
    await userEvent.click(card(suggestion).getByRole('button', ACCEPT));
    await expect.element(card(suggestion).getByText('Saved')).toBeVisible();
  };
  const saveNoteAsItIs = async (note: { title: string }) => {
    await userEvent.click(noteCard(note).getByRole('button', SAVE_NOTE));
    await userEvent.click(
      screen.getByRole('dialog', { name: 'New note' }).getByRole('button', SAVE_NOTE)
    );
    await expect.element(noteCard(note).getByText('Saved')).toBeVisible();
  };
  const closeDialog = async () => {
    await userEvent.click(dialog.getByRole('button', { name: 'Close dialog' }));
    await expect.element(dialog).not.toBeInTheDocument();
  };
  return {
    screen,
    dialog,
    send,
    accept,
    saveNoteAsItIs,
    closeDialog,
    card,
    noteCard,
    state,
    highlightFlashcards: (highlightId: number) =>
      state.book.chapters
        .flatMap(({ highlights }) => highlights)
        .find(({ id }) => id === highlightId)?.flashcards,
    savedFlashcards: () => state.book.book_flashcards ?? [],
  };
};

const discuss = async (...replies: SendChatMessageResponse[]) => {
  const { dialog, closeDialog, ...rest } = await converse('discussion', replies);
  return { discussion: dialog, closeDiscussion: closeDialog, ...rest };
};

const discussSuggestions = (...flashcard_suggestions: AIChatSessionFlashcardSuggestionItem[]) =>
  discuss(aReply({ flashcard_suggestions }), aReply({ message: 'Gladly' }));

const discussNotes = (...note_suggestions: AIChatSessionNoteSuggestionItem[]) =>
  discuss(aReply({ note_suggestions }), aReply({ message: 'Gladly' }));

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

/** Holds the next messages' answers: `answer`'s, or the next of the chat's replies without one. */
const holdTheAnswer = (answer: () => Response | undefined = () => undefined) => {
  const hold = aHold();
  worker.use(
    http.post('/api/v1/ai-chat-sessions/:aiChatSessionId/messages', async () => {
      await hold.released;
      return answer();
    })
  );
  return hold;
};

const ACCEPT = { name: 'Accept suggestion' };
const EDIT = { name: 'Edit suggestion' };
const REJECT = { name: 'Reject suggestion' };
const SAVE_ALL = { name: 'Save all' };
const SAVE_NOTE = { name: 'Save' };
const REJECT_NOTE = { name: 'Reject' };
const SEND = { name: 'Send message' };

test('an accepted suggestion is marked saved and shows up in the chapter flashcards', async () => {
  const { screen, card, savedFlashcards, closeDiscussion } = await discussSuggestions(GATE, FENCE);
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

  await closeDiscussion();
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
  const { screen, discussion, card, highlightFlashcards, savedFlashcards, closeDiscussion } =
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

  await closeDiscussion();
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

test('a note suggestion is saved as edited, marked saved and listed in the chapter notes', async () => {
  const newerHighlightId = 301;
  const suggestion = { ...GATE_NOTE, highlight_ids: [HIGHLIGHT.id, newerHighlightId] };
  const { screen, send, noteCard, state, closeDiscussion } = await discussNotes(suggestion);
  await expect.element(noteCard(GATE_NOTE).getByText('Term')).toBeVisible();
  await expect.element(noteCard(GATE_NOTE).getByText('way in', { exact: true })).toBeVisible();
  await expect.element(noteCard(GATE_NOTE).getByText(HIGHLIGHT.text)).toBeVisible();

  await userEvent.click(noteCard(GATE_NOTE).getByRole('button', SAVE_NOTE));

  const editor = screen.getByRole('dialog', { name: 'New note' });
  const title = editor.getByRole('textbox', { name: 'Title' });
  await expect.element(title).toHaveValue(GATE_NOTE.title);
  await expect.element(editor.getByRole('textbox', { name: /^Note/ })).toHaveValue(GATE_NOTE.body);
  await expect.element(editor.getByRole('combobox', { name: 'Kind' })).toHaveTextContent('Term');
  await expect.element(editor.getByRole('button', { name: CHAPTER.name })).toBeVisible();
  expect(state.notes).toEqual([]);

  const edited = { title: 'A gate' };
  await userEvent.fill(title, edited.title);
  await userEvent.click(editor.getByRole('button', SAVE_NOTE));

  await expect.element(editor).not.toBeInTheDocument();
  await expect.element(noteCard(edited).getByText('Saved')).toBeVisible();
  await expect.element(noteCard(edited)).toHaveFocus();
  expect(noteCard(edited).getByRole('button').elements()).toEqual([]);
  expect(state.notes).toMatchObject([{ ...suggestion, ...edited, chapter_ids: [CHAPTER.id] }]);
  await send('Tell me more');
  await expect.element(noteCard(edited).getByText('Saved')).toBeVisible();

  await closeDiscussion();
  await userEvent.click(screen.getByRole('tab', { name: /^Notes/ }));
  await expect
    .element(screen.getByRole('tabpanel').getByRole('button', { name: edited.title }))
    .toBeVisible();
});

test('closing the editor without saving leaves the note suggestion on offer', async () => {
  const { screen, noteCard, state } = await discussNotes(GATE_NOTE);
  const save = noteCard(GATE_NOTE).getByRole('button', SAVE_NOTE);

  await userEvent.click(save);
  const editor = screen.getByRole('dialog', { name: 'New note' });
  await userEvent.fill(editor.getByRole('textbox', { name: 'Title' }), 'Something else');
  await userEvent.click(editor.getByRole('button', { name: 'Cancel' }));

  await expect.element(editor).not.toBeInTheDocument();
  await expect.element(save).toHaveFocus();
  expect(state.notes).toEqual([]);

  await userEvent.click(save);
  await expect.element(editor.getByRole('textbox', { name: 'Title' })).toHaveValue(GATE_NOTE.title);
});

test('the note editor stays open until its save has ended', async () => {
  const { screen, noteCard, state } = await discussNotes(GATE_NOTE);
  const hold = aHold();
  worker.use(http.post('/api/v1/notes', () => hold.released.then(() => undefined)));
  await userEvent.click(noteCard(GATE_NOTE).getByRole('button', SAVE_NOTE));
  const editor = screen.getByRole('dialog', { name: 'New note' });

  await userEvent.click(editor.getByRole('button', SAVE_NOTE));
  await expect.element(editor.getByRole('button', { name: 'Saving...' })).toBeDisabled();
  await expect
    .poll(() => editor.element().parentElement?.contains(document.activeElement))
    .toBe(true);
  await userEvent.keyboard('{Escape}');
  await afterFrames();
  await expect.element(editor).toBeVisible();

  hold.release();

  await expect.element(noteCard(GATE_NOTE).getByText('Saved')).toBeVisible();
  expect(state.notes).toHaveLength(1);
});

test('each note of a reply is saved or rejected on its own', async () => {
  const { discussion, noteCard, state, saveNoteAsItIs } = await discussNotes(GATE_NOTE, FENCE_NOTE);

  await userEvent.click(noteCard(GATE_NOTE).getByRole('button', REJECT_NOTE));

  await expect.element(noteCard(GATE_NOTE)).not.toBeInTheDocument();
  await expect.element(noteCard(FENCE_NOTE)).toHaveFocus();

  await saveNoteAsItIs(FENCE_NOTE);
  expect(state.notes.map(({ title }) => title)).toEqual([FENCE_NOTE.title]);
  await expect.element(discussion.getByRole('region', { name: 'Suggested notes' })).toBeVisible();
});

test('rejecting the only note keeps the keyboard in the discussion', async () => {
  const { discussion, noteCard, state } = await discussNotes(GATE_NOTE);

  await userEvent.click(noteCard(GATE_NOTE).getByRole('button', REJECT_NOTE));

  await expect
    .element(discussion.getByRole('region', { name: 'Suggested notes' }))
    .not.toBeInTheDocument();
  expect(discussion.element().contains(document.activeElement)).toBe(true);
  expect(state.notes).toEqual([]);
});

test('a note and a flashcard of one reply without text are each saved', async () => {
  const { discussion, accept, noteCard, state, savedFlashcards, saveNoteAsItIs } = await discuss(
    aReply({ message: '', flashcard_suggestions: [GATE], note_suggestions: [FENCE_NOTE] })
  );
  await expect.element(noteCard(FENCE_NOTE)).toBeVisible();
  expect(discussion.getByRole('button', { name: 'Save as note' }).elements()).toHaveLength(1);

  await accept(GATE);
  await saveNoteAsItIs(FENCE_NOTE);
  expect(savedFlashcards()).toMatchObject([text(GATE)]);
  expect(state.notes).toMatchObject([{ title: FENCE_NOTE.title, highlight_ids: [] }]);
});

test('a flashcard and a note asked for in a quiz are each saved, and the quiz goes on', async () => {
  const { dialog, send, accept, card, state, savedFlashcards, saveNoteAsItIs } = await converse(
    'quiz',
    [
      aReply({ flashcard_suggestions: [GATE], note_suggestions: [FENCE_NOTE] }),
      aReply({ message: '**Question 2/5:** Who shuts it' }),
    ]
  );

  await accept(GATE);
  await saveNoteAsItIs(FENCE_NOTE);
  expect(savedFlashcards()).toMatchObject([{ ...text(GATE), chapter_id: CHAPTER.id }]);
  expect(state.notes).toMatchObject([{ title: FENCE_NOTE.title, chapter_ids: [CHAPTER.id] }]);

  await send('A way in');

  await expect.element(dialog.getByText('Question 2/5:')).toBeVisible();
  await expect.element(card(GATE).getByText('Saved')).toBeVisible();
  expect(dialog.getByRole('button', { name: 'Save as note' }).elements()).toEqual([]);
});

const LONG_MESSAGE = Array.from({ length: 40 }, (_, line) => `Line ${line}`).join('\n\n');

const boxOf = (shown: Locator) => shown.element().getBoundingClientRect();

test.each([
  ['fits in the dialog', 'Here you go'],
  ['scrolls', LONG_MESSAGE],
])('the input keeps its place while a suggestion expands in a chat that %s', async (_, message) => {
  const { discussion, card } = await discuss(aReply({ message, flashcard_suggestions: [GATE] }));
  const question = card(GATE).getByRole('button', { name: GATE.question });
  const layout = () => ({
    cardHeight: boxOf(card(GATE)).height,
    belowInput: Math.round(
      boxOf(discussion).bottom - boxOf(discussion.getByRole('textbox')).bottom
    ),
  });
  const { belowInput } = layout();

  for (const expanded of ['true', 'false']) {
    const frames = framesUntilStill(layout);
    await userEvent.click(question);
    await expect.element(question).toHaveAttribute('aria-expanded', expanded);
    expect(new Set((await frames).map((frame) => frame.belowInput))).toEqual(new Set([belowInput]));
  }
});

const viewOf = (dialog: Locator) => dialog.element().querySelector('.MuiDialogContent-root')!;

const spaceAround = (shown: Locator, dialog: Locator) => {
  const [box, view] = [boxOf(shown), viewOf(dialog).getBoundingClientRect()];
  return { above: box.top - view.top, below: view.bottom - box.bottom };
};

const expectShownToItsEnd = async (last: Locator, dialog: Locator) => {
  await expect.element(last).toBeVisible();
  await expect.poll(() => spaceAround(last, dialog).below).toBeGreaterThan(20);
};

const expectShownFromItsBeginning = async (first: Locator, dialog: Locator) => {
  await expect.element(first).toBeVisible();
  await expect.poll(() => Math.abs(spaceAround(first, dialog).above - 30)).toBeLessThan(30);
};

/** A chat that already scrolls and gets `reply` next. */
const discussAtLength = async (reply: Partial<SendChatMessageResponse> = {}) => {
  const chat = await discuss(aReply({ message: LONG_MESSAGE }), aReply(reply));
  await expectShownFromItsBeginning(chat.discussion.getByText('Line 0'), chat.discussion);
  return chat;
};

test('a sent message and the wait for its answer are shown, then a tall answer from its beginning', async () => {
  const { discussion } = await discussAtLength({
    message: LONG_MESSAGE.replace(/Line/g, 'Verse'),
    flashcard_suggestions: [GATE],
  });
  const hold = holdTheAnswer();

  const frames = framesUntilStill(() => viewOf(discussion).scrollTop);
  await userEvent.fill(discussion.getByRole('textbox'), 'And more');
  await userEvent.keyboard('{Enter}');
  await frames;

  await expectShownToItsEnd(discussion.getByRole('progressbar'), discussion);
  expect(spaceAround(discussion.getByText('And more'), discussion).above).toBeGreaterThan(0);

  const growth = framesUntilStill(() => viewOf(discussion).scrollHeight);
  hold.release();
  await growth;

  await expectShownFromItsBeginning(discussion.getByText('Verse 0'), discussion);
});

test('a user who scrolls while a reply appears is left where they are', async () => {
  const { discussion, card, send } = await discussAtLength({
    flashcard_suggestions: [GATE, FENCE, FIELD],
  });
  const view = viewOf(discussion);

  const sent = send('And more');
  while (card(FIELD).elements().length === 0) await afterFrames(1);
  view.dispatchEvent(new WheelEvent('wheel'));
  view.scrollTop = 100;
  await framesUntilStill(() => view.scrollHeight);
  await sent;

  expect(view.scrollTop).toBe(100);
});

/** Sends a message that fails in a discussion that scrolls, then sends it again. */
const expectFailureInViewUntilSentAgain = async () => {
  const { discussion } = await discuss(aReply({ message: LONG_MESSAGE }));
  await expectShownFromItsBeginning(discussion.getByText('Line 0'), discussion);
  const input = discussion.getByRole('textbox');
  const alert = discussion.getByRole('alert');

  await userEvent.fill(input, 'And more');
  await userEvent.keyboard('{Enter}');

  await expect.element(alert).toBeInViewport({ ratio: 1 });
  await expect.element(input).toHaveValue('And more');
  await expect.element(input).toBeInViewport({ ratio: 1 });
  const view = viewOf(discussion);
  for (const scrollTop of [0, view.scrollHeight]) {
    view.scrollTop = scrollTop;
    await afterFrames();
    await expect.element(alert).toBeInViewport({ ratio: 1 });
  }

  const hold = holdTheAnswer(() => HttpResponse.json(aReply({ message: 'Gladly' })));
  await userEvent.click(input);
  await userEvent.keyboard('{Enter}');

  await expect.element(discussion.getByRole('progressbar')).toBeVisible();
  await expect.element(alert).not.toBeInTheDocument();
  hold.release();
  await expect.element(discussion.getByText('Gladly')).toBeVisible();
};

test('a message that fails to send says so in view until it is sent again', async () => {
  await expectFailureInViewUntilSentAgain();
});

test('a message that fails to send says so in view on a small phone', async () => {
  await atCompactViewport(() => expectFailureInViewUntilSentAgain(), { height: 500 });
});

/** A discussion whose next message is on its way until `answer` lets it through or fails it. */
const discussWithMessageOnItsWay = async (sendWith: 'Enter' | 'the send button') => {
  const chat = await discuss(
    aReply({ flashcard_suggestions: [GATE] }),
    aReply({ message: 'Gladly' })
  );
  const { discussion } = chat;
  const input = discussion.getByRole('textbox');
  let succeeds = true;
  const hold = holdTheAnswer(() =>
    succeeds ? undefined : new HttpResponse(null, { status: 500 })
  );

  await userEvent.fill(input, 'And more');
  if (sendWith === 'Enter') await userEvent.keyboard('{Enter}');
  else await userEvent.click(discussion.getByRole('button', SEND));
  await expect.element(discussion.getByRole('progressbar')).toBeVisible();

  const answer = async (outcome: 'reply' | 'failure') => {
    succeeds = outcome === 'reply';
    hold.release();
    await expect
      .element(succeeds ? discussion.getByText('Gladly') : discussion.getByRole('alert'))
      .toBeVisible();
    await afterTheAnswersRender(chat.screen.queryClient);
  };
  return { ...chat, input, answer };
};

test.each(['Enter', 'the send button'] as const)(
  'after a reply to a message sent with %s the user types on without a click',
  async (sendWith) => {
    const { input, answer } = await discussWithMessageOnItsWay(sendWith);

    await answer('reply');
    await userEvent.keyboard('One more thing');

    await expect.element(input).toHaveValue('One more thing');
  }
);

test.each(['Enter', 'the send button'] as const)(
  'a message sent with %s that fails goes back into the input, where the user types on',
  async (sendWith) => {
    const { input, answer } = await discussWithMessageOnItsWay(sendWith);

    await answer('failure');
    await expect.element(input).toHaveValue('And more');
    await userEvent.keyboard(' of it');

    await expect.element(input).toHaveValue('And more of it');
  }
);

test('what the user types while a message sends waits for its reply', async () => {
  const { discussion, input, answer } = await discussWithMessageOnItsWay('Enter');

  await userEvent.keyboard('One more thing{Enter}');
  await expect.element(input).toHaveValue('One more thing');
  await expect.element(discussion.getByRole('button', SEND)).toBeDisabled();
  await answer('reply');

  await expect.element(input).toHaveValue('One more thing');
  await expect.element(discussion.getByRole('button', SEND)).toBeEnabled();
});

test('a message that fails goes back before what the user typed meanwhile', async () => {
  const { input, answer } = await discussWithMessageOnItsWay('Enter');

  await userEvent.keyboard('One more thing');
  await answer('failure');

  await expect.element(input).toHaveValue('And more\nOne more thing');
});

test.each(['reply', 'failure'] as const)(
  'a %s leaves the keyboard where the user moved it meanwhile',
  async (outcome) => {
    const { card, answer } = await discussWithMessageOnItsWay('Enter');
    const question = card(GATE).getByRole('button', { name: GATE.question });
    await userEvent.click(question);

    await answer(outcome);

    await expect.element(question).toHaveFocus();
  }
);

const WAITING = {
  atFirst: 'Thinking...',
  afterAWhile: 'Still working. This can take a while if I search your books...',
};

test.each(['reply', 'failure'] as const)(
  'a long wait is announced as still going on, until a %s ends it and the next one starts over',
  async (outcome) => {
    fakeTheClock();
    const { discussion, input, answer } = await discussWithMessageOnItsWay('Enter');
    const status = discussion.getByRole('status');
    const announcer = status.element();
    await expect.element(status).toHaveTextContent(WAITING.atFirst);

    await vi.advanceTimersByTimeAsync(10_000);
    await expect.element(status).toHaveTextContent(WAITING.afterAWhile);

    await answer(outcome);
    await expect.element(status).toBeEmptyDOMElement();

    const next = holdTheAnswer(() => HttpResponse.json(aReply({ message: 'At last' })));
    await userEvent.fill(input, 'One more thing');
    await userEvent.keyboard('{Enter}');
    await expect.element(status).toHaveTextContent(WAITING.atFirst);
    expect(status.element()).toBe(announcer);

    next.release();
    await expect.element(discussion.getByText('At last')).toBeVisible();
  }
);

test('a discussion that fails to start offers to try again', async () => {
  const { handlers } = bookApi({ book: aBookDetails({ chapters: [CHAPTER] }) });
  worker.use(
    settingsWithAi(true),
    ...handlers,
    http.post(
      '/api/v1/chapters/:chapterId/discussion-sessions',
      () => new HttpResponse(null, { status: 500 }),
      { once: true }
    ),
    ...aiChatSessionApi('discussion', [])
  );
  const screen = await renderApp({ path: `/book/1/structure?chapterId=${CHAPTER.id}` });
  await userEvent.click(screen.getByRole('button', { name: OPENED_WITH.discussion }));
  const discussion = screen.getByRole('dialog', { name: /^discussion:/i });

  await expect.element(discussion.getByRole('alert')).toBeVisible();
  expect(discussion.getByRole('alert').elements()).toHaveLength(1);
  await expect.element(discussion.getByRole('textbox')).toBeDisabled();
  await userEvent.click(discussion.getByRole('button', { name: 'Try again' }));

  await expect.element(discussion.getByRole('textbox')).toBeEnabled();
  await expect.element(discussion.getByRole('alert')).not.toBeInTheDocument();
});

const BOOK = { id: 1, title: 'The open field' };
const HIGHLIGHT_SOURCE = {
  id: 's7',
  kind: 'highlight',
  highlight_id: HIGHLIGHT.id,
  book: BOOK,
  chapter_name: 'On gates',
  text: HIGHLIGHT.text,
} satisfies CitedHighlight;
const NOTE_SOURCE = {
  id: 's2',
  kind: 'note',
  note_id: 40,
  book: { id: 2, title: 'Salt and timber' },
  title: 'Fences',
  text: `A fence **keeps out**.\n\n${'Long. '.repeat(300)}`,
} satisfies CitedNote;
const DIGEST_SOURCE = {
  id: 's3',
  kind: 'digest',
  chapter_id: 11,
  book: BOOK,
  chapter_name: 'On walls',
  text: 'Walls stay shut.',
} satisfies CitedDigest;
const CITED = aReply({
  message: 'Gates open [s7]. Fences do not [s2][s3], unlike gates [s7] here',
  sources: [HIGHLIGHT_SOURCE, NOTE_SOURCE, DIGEST_SOURCE],
});

test('citations are numbered from 1 in every reply, in the order of first use', async () => {
  const { discussion, send } = await discuss(
    CITED,
    aReply({ message: 'Walls![s3] again', sources: [DIGEST_SOURCE] })
  );

  await expect
    .element(discussion.getByText('Gates open 1. Fences do not 23, unlike gates 1 here'))
    .toBeVisible();

  await send('Tell me more');

  await expect.element(discussion.getByText('Walls!1 again')).toBeVisible();
});

test('a citation opens its source, which opens in a new tab', async () => {
  const { screen, discussion } = await discuss(CITED);
  const citation = discussion.getByRole('button', { name: 'Source 1' }).first();

  await userEvent.click(citation);

  const source = screen.getByRole('dialog', { name: 'Source 1' });
  await expect.element(source.getByText('Highlight', { exact: true })).toBeVisible();
  await expect.element(source.getByText('On gates')).toBeVisible();
  await expect.element(source.getByText(HIGHLIGHT.text)).toBeVisible();
  expect(source.getByText(/^Other book/).elements()).toEqual([]);
  const link = source.getByRole('link', { name: 'Open highlight' });
  await expect.element(link).toHaveAttribute('href', '/book/1/highlights?highlightId=300');
  await expect.element(link).toHaveAttribute('target', '_blank');

  await userEvent.keyboard('{Escape}');

  await expect.element(source).not.toBeInTheDocument();
  await expect.element(discussion).toBeVisible();
  await expect.element(citation).toHaveFocus();
});

test('the folded list of sources opens the same sources', async () => {
  const { screen, discussion } = await discuss(CITED);
  const toggle = discussion.getByRole('button', { name: '3 sources' });
  await expect.element(toggle).toHaveAttribute('aria-expanded', 'false');
  expect(discussion.getByRole('button', { name: /Fences/ }).elements()).toEqual([]);

  await userEvent.click(toggle);
  await userEvent.click(discussion.getByRole('button', { name: /Note Fences/ }));

  const note = screen.getByRole('dialog', { name: 'Source 2' });
  await expect.element(note.getByText('Other book: Salt and timber')).toBeVisible();
  await expect.element(note.getByText('keeps out', { exact: true })).toBeVisible();
  await expect
    .element(note.getByRole('link', { name: 'Open note' }))
    .toHaveAttribute('href', '/book/2/notes?noteId=40');
  expect(note.element().getBoundingClientRect().height).toBeLessThan(400);

  await userEvent.keyboard('{Escape}');
  await userEvent.click(discussion.getByRole('button', { name: /Digest On walls/ }));

  await expect
    .element(
      screen.getByRole('dialog', { name: 'Source 3' }).getByRole('link', { name: 'Open chapter' })
    )
    .toHaveAttribute('href', '/book/1/structure?chapterId=11');
});

const TEXT_LIKE_MARKDOWN = 'It does not *tire*.';
const BOOK_TEXT_SOURCE = {
  id: 's4',
  kind: 'book_text',
  book: BOOK,
  chapter_name: 'On hinges',
  start_xpoint: '/body/DocFragment[3]/body/p[2]/text().0',
  end_xpoint: '/body/DocFragment[3]/body/p[4]/text().80',
  text: TEXT_LIKE_MARKDOWN,
  overlaps_highlight: true,
} satisfies CitedBookText;
const HIGHLIGHTED_HERE = 'You highlighted something here';

test('cited book text opens in the reader at its place', async () => {
  const { screen, discussion } = await discuss(
    aReply({ message: 'They turn [s4].', sources: [BOOK_TEXT_SOURCE] })
  );

  await userEvent.click(discussion.getByRole('button', { name: 'Source 1' }));

  const source = screen.getByRole('dialog', { name: 'Source 1' });
  await expect.element(source.getByText('Book text', { exact: true })).toBeVisible();
  await expect.element(source.getByText('On hinges')).toBeVisible();
  await expect.element(source.getByText(TEXT_LIKE_MARKDOWN)).toBeVisible();
  await expect.element(source.getByText(HIGHLIGHTED_HERE)).toBeVisible();
  const link = source.getByRole('link', { name: 'Open in reader' });
  await expect.element(link).toHaveAttribute('target', '_blank');
  const address = new URL((link.element() as HTMLAnchorElement).href);
  expect(address.pathname).toBe('/book/1/read');
  expect(Object.fromEntries(address.searchParams)).toEqual({
    startXpoint: BOOK_TEXT_SOURCE.start_xpoint,
    endXpoint: BOOK_TEXT_SOURCE.end_xpoint,
  });
});

test('cited book text without a highlight does not mention one', async () => {
  const { screen, discussion } = await discuss(
    aReply({
      message: 'They turn [s4].',
      sources: [{ ...BOOK_TEXT_SOURCE, overlaps_highlight: false }],
    })
  );

  await userEvent.click(discussion.getByRole('button', { name: 'Source 1' }));

  const source = screen.getByRole('dialog', { name: 'Source 1' });
  await expect.element(source.getByRole('link', { name: 'Open in reader' })).toBeVisible();
  expect(source.getByText(HIGHLIGHTED_HERE).elements()).toEqual([]);
});

test('a phone shows a source in a sheet over the chat', async () => {
  await atCompactViewport(async () => {
    const { screen, discussion } = await discuss(CITED);

    await userEvent.click(discussion.getByRole('button', { name: 'Source 1' }).first());

    const sheet = screen.getByRole('dialog', { name: 'Source 1' });
    await expect.element(sheet.getByRole('link', { name: 'Open highlight' })).toBeVisible();
    await userEvent.click(sheet.getByRole('button', { name: 'Close' }));
    await expect.element(sheet).not.toBeInTheDocument();
    await expect.element(discussion).toBeVisible();
  });
});

test('a reply saved as a note has no citations', async () => {
  const { screen, discussion } = await discuss(CITED);

  await userEvent.click(discussion.getByRole('button', { name: 'Save as note' }).last());

  await expect
    .element(
      screen.getByRole('dialog', { name: 'New note' }).getByRole('textbox', { name: /^Note/ })
    )
    .toHaveValue('Gates open. Fences do not, unlike gates here');
});

test('text that only looks like a marker stays as it is', async () => {
  const { discussion } = await discuss(aReply({ message: 'Read rows[s1] first' }));

  await expect.element(discussion.getByText('Read rows[s1] first')).toBeVisible();
  expect(discussion.getByRole('button', { name: /source/i }).elements()).toEqual([]);
});
