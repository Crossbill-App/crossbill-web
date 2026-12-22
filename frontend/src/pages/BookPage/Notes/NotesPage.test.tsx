import { aBookDetails, aFlashcard } from '@tests/fixtures/book';
import { aNote } from '@tests/fixtures/notes';
import { aNoteMatch } from '@tests/fixtures/search';
import { clearFiltersFromEmptyState } from '@tests/harness/filters';
import {
  expectQuestionEditedInTab,
  expectSuggestionSavedFromDialog,
  openFlashcardsTab,
  saveFlashcardDialog,
} from '@tests/harness/flashcardDialog';
import { renderApp } from '@tests/harness/renderApp';
import { settingsWithAi, settingsWithEmbeddings } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { globalSearchApi } from '@tests/msw/searchApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

type Screen = Awaited<ReturnType<typeof renderApp>>;

const NOTES_SEARCH_PLACEHOLDER = 'Search notes by meaning...';

const openNoteForEditing = async (screen: Screen, title: string) => {
  await userEvent.click(screen.getByRole('button', { name: new RegExp(title) }));
  await userEvent.click(screen.getByRole('button', { name: 'Edit note' }));
};

/**
 * Two notes on the page — enough for a search to prove it intersects with
 * the page's own list rather than rendering matches verbatim. Author overridden:
 * the default 'Ada Lovelace' collides with a note of the same title, and the
 * book title heading persists through filtering.
 */
const aTwoNoteBook = () =>
  bookApi({
    book: aBookDetails({ authors: 'Grace Hopper' }),
    notes: [
      aNote({ id: 100, title: 'Ada Lovelace' }),
      aNote({ id: 101, title: 'Difference Engine' }),
    ],
  });

test('renaming a note updates the notes list', async () => {
  const { handlers } = bookApi({
    book: aBookDetails(),
    notes: [aNote({ id: 100, title: 'Analytical Engine' })],
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1/notes' });
  await expect.element(screen.getByRole('heading', { name: 'Analytical Engine' })).toBeVisible();

  await openNoteForEditing(screen, 'Analytical Engine');
  const dialog = screen.getByRole('dialog');
  await userEvent.fill(dialog.getByRole('textbox', { name: 'Title' }), 'Difference Engine');
  await userEvent.click(dialog.getByRole('button', { name: 'Save' }));
  await userEvent.click(dialog.getByRole('button', { name: 'Close dialog' }));

  await expect.element(screen.getByRole('heading', { name: 'Difference Engine' })).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Analytical Engine' }).elements()).toHaveLength(0);
});

test('a failed save reports the error and leaves the note unchanged', async () => {
  const { handlers } = bookApi({
    book: aBookDetails(),
    notes: [aNote({ id: 100, title: 'Analytical Engine' })],
  });
  worker.use(...handlers);
  // Registered last, so it takes precedence over the happy-path PUT above.
  worker.use(http.put('/api/v1/notes/:noteId', () => new HttpResponse(null, { status: 500 })));

  const screen = await renderApp({ path: '/book/1/notes' });
  await expect.element(screen.getByRole('heading', { name: 'Analytical Engine' })).toBeVisible();

  await openNoteForEditing(screen, 'Analytical Engine');
  const dialog = screen.getByRole('dialog');
  await userEvent.fill(dialog.getByRole('textbox', { name: 'Title' }), 'Difference Engine');
  await userEvent.click(dialog.getByRole('button', { name: 'Save' }));

  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'Failed to update note' }))
    .toBeVisible();

  await userEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
  await userEvent.click(dialog.getByRole('button', { name: 'Close dialog' }));

  await expect.element(screen.getByRole('heading', { name: 'Analytical Engine' })).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Difference Engine' }).elements()).toHaveLength(0);
});

test('searching notes lists only the notes on this page that matched', async () => {
  const { handlers } = aTwoNoteBook();
  worker.use(
    settingsWithEmbeddings(true),
    ...globalSearchApi({
      engines: {
        notes: [
          aNoteMatch({ id: 101, title: 'Difference Engine', score: 0.71 }),
          // A match the page does not hold: notes can link to several books, so
          // the page must intersect with its own list, not render matches.
          aNoteMatch({ id: 999, title: 'Analytical Engine', score: 0.9 }),
        ],
      },
    }),
    ...handlers
  );

  const screen = await renderApp({ path: '/book/1/notes' });
  await expect.element(screen.getByRole('heading', { name: 'Ada Lovelace' })).toBeVisible();

  await userEvent.fill(screen.getByPlaceholder(NOTES_SEARCH_PLACEHOLDER), 'engines');
  await userEvent.keyboard('{Enter}');

  await expect
    .element(screen.getByRole('heading', { name: 'Ada Lovelace' }))
    .not.toBeInTheDocument();
  await expect.element(screen.getByRole('heading', { name: 'Difference Engine' })).toBeVisible();
  expect(screen.getByRole('heading', { name: 'Analytical Engine' }).elements()).toHaveLength(0);
});

test('with embeddings off, the notes tab neither offers nor applies a search', async () => {
  const { handlers } = aTwoNoteBook();
  worker.use(settingsWithEmbeddings(false), ...handlers);

  const screen = await renderApp({ path: '/book/1/notes?queryText=engines' });

  await expect.element(screen.getByPlaceholder(NOTES_SEARCH_PLACEHOLDER)).not.toBeInTheDocument();
  await expect.element(screen.getByRole('heading', { name: 'Ada Lovelace' })).toBeVisible();
  await expect.element(screen.getByRole('heading', { name: 'Difference Engine' })).toBeVisible();
});

/**
 * The two-note book with an embedding search that matches nothing: "underwater"
 * is unlisted, so every group comes back empty.
 */
const renderNotesMatchingNothing = async () => {
  const { handlers } = aTwoNoteBook();
  worker.use(settingsWithEmbeddings(true), ...globalSearchApi({ underwater: {} }), ...handlers);
  return renderApp({ path: '/book/1/notes' });
};

test('a query that matches none of the notes on this page shows the search empty state', async () => {
  const screen = await renderNotesMatchingNothing();
  await expect.element(screen.getByRole('heading', { name: 'Ada Lovelace' })).toBeVisible();

  await userEvent.fill(screen.getByPlaceholder(NOTES_SEARCH_PLACEHOLDER), 'underwater');
  await userEvent.keyboard('{Enter}');

  await expect.element(screen.getByText(/No notes match/)).toBeVisible();
  await expect
    .element(screen.getByRole('heading', { name: 'Ada Lovelace' }))
    .not.toBeInTheDocument();
  expect(screen.getByRole('heading', { name: 'Difference Engine' }).elements()).toHaveLength(0);
});

test('a failed search reports the error and keeps every note listed', async () => {
  const { handlers } = bookApi({
    // Same author override as above, and for the same reason.
    book: aBookDetails({ authors: 'Grace Hopper' }),
    notes: [aNote({ id: 100, title: 'Ada Lovelace' })],
  });
  worker.use(
    settingsWithEmbeddings(true),
    http.get('/api/v1/search', () => new HttpResponse(null, { status: 500 })),
    ...handlers
  );

  const screen = await renderApp({ path: '/book/1/notes' });
  await userEvent.fill(screen.getByPlaceholder(NOTES_SEARCH_PLACEHOLDER), 'engines');
  await userEvent.keyboard('{Enter}');

  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'Search failed' }))
    .toBeVisible();
  await expect.element(screen.getByRole('heading', { name: 'Ada Lovelace' })).toBeVisible();
});

test('clearing the filters from the empty state brings the notes back', async () => {
  const screen = await renderNotesMatchingNothing();
  await userEvent.fill(screen.getByPlaceholder(NOTES_SEARCH_PLACEHOLDER), 'underwater');
  await userEvent.keyboard('{Enter}');
  await clearFiltersFromEmptyState();

  await expect.element(screen.getByRole('heading', { name: 'Ada Lovelace' })).toBeVisible();
  await expect.element(screen.getByRole('heading', { name: 'Difference Engine' })).toBeVisible();
  // The query is gone from the field too, not just from the results.
  await expect.element(screen.getByPlaceholder(NOTES_SEARCH_PLACEHOLDER)).toHaveValue('');
});

test("a flashcard made from a note's dialog shows the note and lists under it", async () => {
  worker.use(
    ...bookApi({ book: aBookDetails(), notes: [aNote({ id: 100, title: 'Analytical Engine' })] })
      .handlers
  );

  const screen = await renderApp({ path: '/book/1/notes?noteId=100' });
  const flashcards = await openFlashcardsTab(screen);
  await userEvent.click(flashcards.getByRole('button', { name: 'New flashcard' }));

  await expect
    .element(
      screen
        .getByRole('dialog', { name: 'New flashcard' })
        .getByRole('heading', { name: 'Analytical Engine' })
    )
    .toBeVisible();
  await saveFlashcardDialog(screen, 'New flashcard', {
    question: 'Who designed it?',
    answer: 'Charles Babbage.',
  });

  await expect
    .element(screen.getByRole('tabpanel').getByRole('button', { name: 'Who designed it?' }))
    .toBeVisible();
});

test("editing a flashcard from a note's dialog updates it there", async () => {
  const flashcard = aFlashcard({ id: 700, note_id: 100, question: 'Who designed it?' });
  worker.use(
    ...bookApi({
      book: aBookDetails({ book_flashcards: [flashcard] }),
      notes: [aNote({ id: 100, title: 'Analytical Engine', flashcards: [flashcard] })],
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/notes?noteId=100' });
  await expectQuestionEditedInTab(screen, 'Who designed it?', 'Who first programmed it?');
});

test('an edited suggestion for a note is saved as manual, under that note', async () => {
  const api = bookApi({
    book: aBookDetails(),
    notes: [aNote({ id: 100, title: 'Analytical Engine' })],
  });
  worker.use(
    settingsWithAi(true),
    http.get('/api/v1/notes/:noteId/flashcard_suggestions', () =>
      HttpResponse.json({ items: [{ question: 'Who designed it?', answer: 'Babbage.' }] })
    ),
    ...api.handlers
  );

  const screen = await renderApp({ path: '/book/1/notes?noteId=100' });
  await expectSuggestionSavedFromDialog(
    screen,
    { question: 'Who designed it?', answer: 'Babbage.' },
    { question: 'Who designed the engine?' }
  );
  expect(api.state.notes[0].flashcards).toMatchObject([
    { question: 'Who designed the engine?', answer: 'Babbage.', note_id: 100, origin: 'manual' },
  ]);
});

test('a book with no notes says so, and offers nothing to search or clear', async () => {
  worker.use(
    ...bookApi({ book: aBookDetails(), notes: [] }).handlers,
    settingsWithEmbeddings(true)
  );

  const screen = await renderApp({ path: '/book/1/notes' });

  await expect.element(screen.getByRole('main').getByRole('status')).toBeVisible();
  expect(screen.getByPlaceholder(NOTES_SEARCH_PLACEHOLDER).elements()).toHaveLength(0);
  expect(screen.getByRole('button', { name: 'Clear filters' }).elements()).toHaveLength(0);
});

test('a new Note opens with its title field focused', async () => {
  worker.use(...aTwoNoteBook().handlers);
  const screen = await renderApp({ path: '/book/1/notes' });

  await userEvent.click(screen.getByRole('button', { name: 'Add note' }));

  await expect.element(screen.getByRole('textbox', { name: 'Title' })).toHaveFocus();
});

test('deleting a Note asks first, with the delete button focused', async () => {
  worker.use(...aTwoNoteBook().handlers);
  const screen = await renderApp({ path: '/book/1/notes' });

  await userEvent.click(screen.getByRole('button', { name: /Ada Lovelace/ }));
  await userEvent.click(screen.getByRole('button', { name: /Delete/ }));

  await expect
    .element(screen.getByRole('alertdialog').getByRole('button', { name: 'Delete' }))
    .toHaveFocus();
});
