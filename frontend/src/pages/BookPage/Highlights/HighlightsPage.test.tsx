import { DEFAULT_COLOR_CODE } from '@/utils/colorUtils.ts';
import {
  aBookDetails,
  aChapter,
  aFlashcard,
  aHighlight,
  KOREADER_COLOR_CODE,
} from '@tests/fixtures/book';
import { aNote } from '@tests/fixtures/notes';
import { clearFiltersFromEmptyState } from '@tests/harness/filters';
import {
  expectQuestionEditedInTab,
  expectSuggestionAccepted,
  expectSuggestionSavedFromDialog,
  openFirstSuggestion,
  openFlashcardsTab,
  saveFlashcardDialog,
  suggestFlashcards,
} from '@tests/harness/flashcardDialog';
import { renderApp } from '@tests/harness/renderApp';
import { settingsWithAi } from '@tests/msw/auth';
import { bookApi } from '@tests/msw/bookApi';
import { aHold } from '@tests/msw/hold';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test, vi } from 'vitest';
import { userEvent } from 'vitest/browser';

type Screen = Awaited<ReturnType<typeof renderApp>>;

const DATE_OUT_OF_RANGE = 'Enter a date in the allowed range.';
const RANGE_IS_REVERSED = 'From must be on or before To.';

const A_HIGHLIGHT = 'The map is not the territory.';
const ANOTHER_HIGHLIGHT = 'A second passage.';

const expectHighlightInChapter = async (screen: Screen, chapter: string, highlight: string) => {
  await expect
    .element(screen.getByRole('list', { name: `Highlights in ${chapter}` }).getByText(highlight))
    .toBeVisible();
};

const aDateRangeBook = () =>
  aBookDetails({
    chapters: [
      aChapter({
        id: 10,
        name: 'Boundary chapter',
        highlights: [
          aHighlight({ id: 301, text: 'At midnight', datetime: '2026-07-05T00:00:00' }),
          aHighlight({ id: 302, text: 'Late that night', datetime: '2026-07-05T23:59:59' }),
          aHighlight({ id: 303, text: 'The next day', datetime: '2026-07-06T00:00:00' }),
        ],
      }),
      aChapter({
        id: 20,
        name: 'Filtered chapter',
        highlights: [
          aHighlight({
            id: 304,
            chapter_id: 20,
            text: 'Before the range',
            starred: true,
            datetime: '2026-07-04T23:59:59',
          }),
        ],
      }),
    ],
  });

test('starred highlights are listed in book order, however the list is sorted', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({
      chapters: [
        aChapter({
          id: 10,
          name: 'Opening',
          highlights: [
            aHighlight({ id: 401, text: 'Opening passage', starred: true }),
            aHighlight({ id: 402, text: 'Later passage', starred: true }),
          ],
        }),
      ],
    }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1/highlights' });

  const rail = screen.getByRole('list', { name: 'Starred' });
  await expect.element(rail).toBeVisible();
  const expectBookOrder = () => {
    const [first, second] = rail.getByRole('button').elements();
    expect(first.textContent).toMatch(/^Opening passage/);
    expect(second.textContent).toMatch(/^Later passage/);
  };
  expectBookOrder();

  await userEvent.click(screen.getByRole('button', { name: 'Show newest first' }));
  await expect.element(screen.getByRole('button', { name: 'Show oldest first' })).toBeVisible();
  expectBookOrder();
});

test('starring a highlight from its dialog marks its card and lists it, and unstarring undoes both', async () => {
  worker.use(...bookApi({ book: aBookWithTwoHighlights() }).handlers);
  const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });
  const dialog = screen.getByRole('dialog');
  const starredList = screen.getByRole('list', { name: 'Starred', includeHidden: true });
  const starredCards = screen
    .getByRole('list', { name: /^Highlights in/, includeHidden: true })
    .getByRole('img', { name: 'Starred', includeHidden: true });

  await userEvent.click(dialog.getByRole('button', { name: 'Star', exact: true }));

  await expect.element(dialog.getByRole('button', { name: 'Unstar' })).toBeEnabled();
  await expect.element(starredList).toMatchTextContent(A_HIGHLIGHT.split(' ')[1]);
  expect(starredCards.elements()).toHaveLength(1);

  await userEvent.click(dialog.getByRole('button', { name: 'Unstar' }));

  await expect.element(dialog.getByRole('button', { name: 'Star', exact: true })).toBeEnabled();
  expect(starredList.elements()).toHaveLength(0);
  expect(starredCards.elements()).toHaveLength(0);
});

test('a highlight starred from the search results shows its star there', async () => {
  const { handlers, state } = bookApi({ book: aBookWithTwoHighlights() });
  worker.use(
    ...handlers,
    http.get('/api/v1/books/:bookId/highlights', () =>
      HttpResponse.json({ chapters: state.book.chapters, total: 2 })
    )
  );
  const screen = await renderApp({
    path: '/book/1/highlights?queryText=map&highlightId=301',
  });
  const dialog = screen.getByRole('dialog');

  await userEvent.click(dialog.getByRole('button', { name: 'Star', exact: true }));

  await expect.element(dialog.getByRole('button', { name: 'Unstar' })).toBeVisible();
});

test('a star that fails to save is reported and the highlight stays unstarred', async () => {
  worker.use(
    http.put(
      '/api/v1/books/:bookId/highlights/:highlightId/star',
      () => new HttpResponse(null, { status: 500 })
    ),
    ...bookApi({ book: aBookWithTwoHighlights() }).handlers
  );
  const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });
  const dialog = screen.getByRole('dialog');

  await userEvent.click(dialog.getByRole('button', { name: 'Star', exact: true }));

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect.element(dialog.getByRole('button', { name: 'Star', exact: true })).toBeEnabled();
});

test('hydrates an inclusive range from the URL and clears each bound independently', async () => {
  const { handlers } = bookApi({ book: aDateRangeBook() });
  worker.use(...handlers);

  const screen = await renderApp({
    path: '/book/1/highlights?from=2026-07-05&to=2026-07-05',
  });

  await expect.element(screen.getByText('At midnight')).toBeVisible();
  await expect.element(screen.getByText('Late that night')).toBeVisible();
  expect(screen.getByText('The next day').elements()).toHaveLength(0);
  expect(screen.getByText('Filtered chapter').elements()).toHaveLength(0);
  // The one starred highlight is outside the range, so the rail has
  // nothing left to list.
  expect(screen.getByRole('list', { name: 'Starred' }).elements()).toHaveLength(0);
  await expect.element(screen.getByRole('group', { name: 'From' })).toBeVisible();
  await expect.element(screen.getByRole('group', { name: 'To' })).toBeVisible();

  const fromField = screen.getByRole('group', { name: 'From' });
  const validSearch = window.location.search;
  await userEvent.click(fromField.getByRole('spinbutton', { name: 'Year' }));
  await userEvent.keyboard('1000');
  await expect.element(screen.getByText(DATE_OUT_OF_RANGE)).toBeVisible();
  expect(window.location.search).toBe(validSearch);

  await userEvent.hover(fromField);
  await userEvent.click(fromField.getByRole('button', { name: 'Clear' }));

  await expectHighlightInChapter(screen, 'Filtered chapter', 'Before the range');
  expect(window.location.search).not.toContain('from=');
  expect(window.location.search).toContain('to=2026-07-05');

  const toField = screen.getByRole('group', { name: 'To' });
  await userEvent.hover(toField);
  await userEvent.click(toField.getByRole('button', { name: 'Clear' }));

  await expect.element(screen.getByText('The next day')).toBeVisible();
  // Both bounds gone, so the starred highlight is back in range and the
  // rail lists it again.
  await expect.element(screen.getByRole('list', { name: 'Starred' })).toBeVisible();
  await expectHighlightInChapter(screen, 'Filtered chapter', 'Before the range');
  expect(window.location.search).not.toContain('from=');
  expect(window.location.search).not.toContain('to=');

  screen.router.history.push('/book/1/highlights?from=not-a-date&to=2026-07-05');
  await expect.poll(() => window.location.search).not.toContain('from=');
  expect(window.location.search).toContain('to=2026-07-05');

  await screen.router.navigate({
    to: '/book/$bookId/highlights',
    params: { bookId: '1' },
    search: { from: '2026-07-06', to: '2026-07-05' },
    replace: true,
  });

  await expect.element(screen.getByText(RANGE_IS_REVERSED)).toBeVisible();
  await expect.element(screen.getByText('The next day')).toBeVisible();
});

test('composes date, search, tag, and label filters and shows the generic empty state', async () => {
  const matching = aHighlight({
    id: 401,
    text: 'All filters match',
    datetime: '2026-07-05T12:00:00',
    tags: [{ id: 1, name: 'Keep', tag_group_id: null }],
    label: { color: 'yellow', text: 'Important', color_code: '#F59E0B' },
  });
  const searchChapters = [
    aChapter({
      id: 10,
      highlights: [
        matching,
        aHighlight({
          id: 402,
          text: 'Wrong tag',
          datetime: '2026-07-05T12:00:00',
          tags: [{ id: 2, name: 'Other', tag_group_id: null }],
          label: { color: 'yellow', color_code: '#F59E0B' },
        }),
        aHighlight({
          id: 403,
          text: 'Wrong label',
          datetime: '2026-07-05T12:00:00',
          tags: [{ id: 1, name: 'Keep', tag_group_id: null }],
          label: { color: 'red', color_code: '#EF4444' },
        }),
        aHighlight({
          id: 404,
          text: 'Wrong date',
          datetime: '2026-07-06T12:00:00',
          tags: [{ id: 1, name: 'Keep', tag_group_id: null }],
          label: { color: 'yellow', color_code: '#F59E0B' },
        }),
      ],
    }),
  ];
  const { handlers } = bookApi({
    book: aBookDetails({
      tags: [{ id: 1, name: 'Keep', tag_group_id: null }],
      chapters: searchChapters,
    }),
  });
  worker.use(
    ...handlers,
    http.get('/api/v1/books/:bookId/highlights', () =>
      HttpResponse.json({ chapters: searchChapters, total: 4 })
    )
  );

  const screen = await renderApp({
    path: '/book/1/highlights?queryText=filters&tagId=1&labelColor=yellow&from=2026-07-05&to=2026-07-05',
  });

  await expect.element(screen.getByText('All filters match')).toBeVisible();
  expect(screen.getByText('Wrong tag').elements()).toHaveLength(0);
  expect(screen.getByText('Wrong label').elements()).toHaveLength(0);
  expect(screen.getByText('Wrong date').elements()).toHaveLength(0);

  await screen.router.navigate({
    to: '/book/$bookId/highlights',
    params: { bookId: '1' },
    search: (previous) => ({ ...previous, from: '2026-08-01', to: undefined }),
    replace: true,
  });

  // One control undoes all four: search, tag, label and date range.
  await clearFiltersFromEmptyState();

  await expect.element(screen.getByText('All filters match')).toBeVisible();
  await expect.element(screen.getByText('Wrong tag')).toBeVisible();
  await expect.element(screen.getByText('Wrong label')).toBeVisible();
  await expect.element(screen.getByText('Wrong date')).toBeVisible();
});

test('uses the browser regional locale for date field order', async () => {
  const originalResolvedOptions = Intl.DateTimeFormat.prototype.resolvedOptions;
  const resolvedOptions = vi
    .spyOn(Intl.DateTimeFormat.prototype, 'resolvedOptions')
    .mockImplementation(function (this: Intl.DateTimeFormat) {
      return { ...originalResolvedOptions.call(this), locale: 'fi-FI' };
    });

  try {
    const { handlers } = bookApi({ book: aDateRangeBook() });
    worker.use(...handlers);
    const screen = await renderApp({ path: '/book/1/highlights?from=2026-07-05' });
    const field = screen.getByRole('group', { name: 'From' });
    await expect.element(field).toBeVisible();
    await expect.element(field).toMatchTextContent('05.07.2026');

    const sections = field
      .getByRole('spinbutton')
      .elements()
      .map((element) => element.getAttribute('aria-label'));
    expect(sections).toEqual(['Day', 'Month', 'Year']);
  } finally {
    resolvedOptions.mockRestore();
  }
});

/**
 * The sidebar collapse used to be an `onClick` on a plain `Box`, with a
 * labelled `IconButton` inside it that had no handler of its own — so a
 * keyboard user reached a button that did nothing when activated.
 */
test('the chapters section collapses from the keyboard', async () => {
  const { handlers } = bookApi({ book: aDateRangeBook() });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1/highlights' });
  await expect.element(screen.getByRole('list', { name: 'Chapters' })).toBeVisible();

  const toggle = screen.getByRole('button', { name: 'Collapse chapters list' });
  await expect.element(toggle).toHaveAttribute('aria-expanded', 'true');

  (toggle.element() as HTMLElement).focus();
  await userEvent.keyboard('{Enter}');

  await expect
    .element(screen.getByRole('button', { name: 'Expand chapters list' }))
    .toHaveAttribute('aria-expanded', 'false');
  await expect.element(screen.getByRole('list', { name: 'Chapters' })).not.toBeInTheDocument();
});

test('the chapter sidebar carries both counts, so the number does not change with the tab', async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        chapters: [
          aChapter({
            id: 10,
            name: 'On Attention',
            highlights: [
              aHighlight({ id: 301, text: 'A filter, not a spotlight.', flashcards: [] }),
              aHighlight({
                id: 302,
                text: 'Attention is finite.',
                flashcards: [
                  {
                    id: 700,
                    user_id: 1,
                    book_id: 1,
                    highlight_id: 302,
                    chapter_id: 10,
                    question: 'What is attention?',
                    answer: 'A filter.',
                    status: 'active',
                    origin: 'manual',
                    due: null,
                    last_review: null,
                  },
                ],
              }),
            ],
          }),
        ],
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights' });
  const chapters = screen.getByRole('list', { name: 'Chapters' });

  await expect.element(chapters.getByText('2 highlights')).toBeVisible();
  await expect.element(chapters.getByText('1 flashcard')).toBeVisible();
});

test('the labels section appears with a single label', async () => {
  worker.use(
    // Ahead of the defaults: the first matching handler wins, and `bookApi`
    // serves an empty label list.
    http.get('/api/v1/books/:bookId/highlight-labels', () =>
      HttpResponse.json({
        items: [
          {
            color: 'yellow',
            color_code: '#F59E0B',
            label: 'Important',
            global_label: null,
            highlight_count: 3,
          },
        ],
      })
    ),
    ...bookApi({ book: aBookDetails() }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights' });

  // One label is enough: without the section, naming it or changing its Colour is
  // unreachable. Exactly, because the section's own Edit labels button matches
  // a loose "Labels" too.
  await expect.element(screen.getByText('Labels', { exact: true })).toBeVisible();
  await expect.element(screen.getByText('Important (3)')).toBeVisible();
});

test('a highlight without a label names its color on its card', async () => {
  const { handlers } = bookApi({
    book: aBookDetails({
      chapters: [
        aChapter({
          highlights: [
            aHighlight({
              id: 301,
              text: A_HIGHLIGHT,
              label: { color: 'yellow', color_code: KOREADER_COLOR_CODE.yellow },
            }),
            aHighlight({
              id: 302,
              text: ANOTHER_HIGHLIGHT,
              label: { color: 'magenta', color_code: DEFAULT_COLOR_CODE },
            }),
          ],
        }),
      ],
    }),
  });
  worker.use(...handlers);

  const screen = await renderApp({ path: '/book/1/highlights' });

  const yellowDot = screen
    .getByRole('button', { name: A_HIGHLIGHT })
    .getByRole('img', { name: 'Yellow' });
  await expect.element(yellowDot).toBeVisible();
  await expect
    .element(
      screen.getByRole('button', { name: ANOTHER_HIGHLIGHT }).getByRole('img', { name: 'magenta' })
    )
    .toBeVisible();

  await userEvent.hover(yellowDot);

  await expect.element(screen.getByRole('tooltip', { name: 'Yellow' })).toBeVisible();
});

test('a highlight card counts the notes linked to it', async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        chapters: [
          aChapter({
            id: 10,
            name: 'On Attention',
            highlights: [
              aHighlight({ id: 301, text: 'A filter, not a spotlight.' }),
              aHighlight({ id: 302, text: 'Attention is finite.' }),
            ],
          }),
        ],
      }),
      notes: [
        aNote({ id: 100, title: 'Filters', highlight_ids: [301] }),
        aNote({ id: 101, title: 'Spotlights', highlight_ids: [301] }),
        aNote({ id: 102, title: 'Unlinked', highlight_ids: [] }),
      ],
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights' });

  const linked = screen.getByRole('button', { name: /A filter, not a spotlight/ });
  await expect.element(linked.getByRole('img', { name: '2 notes' })).toBeVisible();

  const bare = screen.getByRole('button', { name: /Attention is finite/ });
  expect(bare.getByRole('img', { name: /note/ }).elements()).toHaveLength(0);
});

/**
 * The other half of the same defect: the tag group's title was a clickable
 * `Box` — no role, no tab stop, no key handler — so the group could only be
 * collapsed with a mouse.
 */
test('a tag group collapses from the keyboard', async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        tags: [{ id: 1, name: 'Keep', tag_group_id: 5 }],
        tag_groups: [{ id: 5, name: 'Themes' }],
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights' });
  const toggle = screen.getByRole('button', { name: /Themes/ });
  await expect.element(toggle).toHaveAttribute('aria-expanded', 'true');
  await expect.element(screen.getByText('Keep')).toBeVisible();

  (toggle.element() as HTMLElement).focus();
  await userEvent.keyboard('{Enter}');

  await expect.element(toggle).toHaveAttribute('aria-expanded', 'false');
  await expect.element(screen.getByText('Keep')).not.toBeInTheDocument();
});

const CLOSE_READING = { id: 5, book_id: 1, name: 'close reading' };

// Counts land in three places on this screen — the statistics strip above the tabs,
// the tab header, and the chapter sidebar — so the header's is only
// unambiguous scoped to `main`.
const aBookWithOneTaggedHighlight = () =>
  aBookDetails({
    tags: [CLOSE_READING],
    highlight_count: 3,
    chapters: [
      aChapter({
        highlights: [
          aHighlight({ id: 301, text: A_HIGHLIGHT }),
          aHighlight({ id: 302, text: ANOTHER_HIGHLIGHT, tags: [CLOSE_READING] }),
          aHighlight({ id: 303, text: 'A third passage.' }),
        ],
      }),
    ],
  });

test('the header says how many highlights the tab is rendering', async () => {
  worker.use(...bookApi({ book: aBookWithOneTaggedHighlight() }).handlers);

  const screen = await renderApp({ path: '/book/1/highlights' });

  await expect
    .element(screen.getByRole('main').getByText('3 highlights', { exact: true }))
    .toBeVisible();
});

test('the header count follows the filter while the statistics strip keeps the total', async () => {
  worker.use(...bookApi({ book: aBookWithOneTaggedHighlight() }).handlers);

  const screen = await renderApp({ path: '/book/1/highlights?tagId=5' });

  await expect
    .element(screen.getByRole('main').getByText('1 highlight', { exact: true }))
    .toBeVisible();
  await expect.element(screen.getByText(ANOTHER_HIGHLIGHT)).toBeVisible();

  // The pair the reader compares: 1 shown here, 3 in the book (ADR-0003).
  await expect.element(screen.getByText('3 highlights', { exact: true })).toBeVisible();
});

const SECOND_HIGHLIGHT = 'Attention is the rarest form of generosity.';

const aBookWithTwoHighlights = () =>
  aBookDetails({
    chapters: [
      aChapter({
        highlights: [
          aHighlight({ id: 301, text: A_HIGHLIGHT }),
          aHighlight({ id: 302, text: SECOND_HIGHLIGHT }),
        ],
      }),
    ],
  });

test('paging the highlight dialog keeps the shown highlight until the next one has loaded', async () => {
  const hold = aHold();
  let nextRequested = false;
  worker.use(
    http.get('/api/v1/books/:bookId/notes', async ({ request }) => {
      if (new URL(request.url).searchParams.get('highlight_id') === '302') {
        nextRequested = true;
        await hold.released;
      }
      return HttpResponse.json({ items: [] });
    }),
    ...bookApi({ book: aBookWithTwoHighlights() }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });
  const dialog = screen.getByRole('dialog');
  await expect.element(dialog.getByText(A_HIGHLIGHT)).toBeVisible();

  await userEvent.keyboard('{ArrowRight}');
  await expect.poll(() => nextRequested).toBe(true);
  await expect.element(dialog.getByText(A_HIGHLIGHT)).toBeVisible();
  await expect.element(dialog.getByText(SECOND_HIGHLIGHT)).not.toBeInTheDocument();

  hold.release();
  await expect.element(dialog.getByText(SECOND_HIGHLIGHT)).toBeVisible();
  await expect.element(dialog.getByText(A_HIGHLIGHT)).not.toBeInTheDocument();
});

/** Opens the first highlight's dialog while its notes fail, until `recover`. */
const openWithFailingNotes = async () => {
  let failing = true;
  worker.use(
    http.get('/api/v1/books/:bookId/notes', () =>
      failing ? new HttpResponse(null, { status: 500 }) : HttpResponse.json({ items: [] })
    ),
    ...bookApi({ book: aBookWithTwoHighlights() }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });
  const dialog = screen.getByRole('dialog');
  await expect.element(dialog.getByRole('alert')).toBeVisible();

  return { screen, dialog, recover: () => (failing = false) };
};

test('a highlight dialog whose content fails to load says so and loads it on retry', async () => {
  const { dialog, recover } = await openWithFailingNotes();
  const failure = dialog.getByRole('alert');

  recover();
  await userEvent.click(failure.getByRole('button', { name: 'Try again' }));

  await expect.element(dialog.getByText(A_HIGHLIGHT)).toBeVisible();
  await expect.element(failure).not.toBeInTheDocument();
});

test('reopening a highlight dialog after a failed load fetches it again', async () => {
  const { screen, recover } = await openWithFailingNotes();
  await userEvent.click(screen.getByRole('button', { name: 'Close dialog' }));
  await expect.element(screen.getByRole('dialog')).not.toBeInTheDocument();

  recover();
  await screen.getByText(A_HIGHLIGHT).click();

  const dialog = screen.getByRole('dialog');
  await expect.element(dialog.getByRole('tab', { name: 'Notes' })).toBeVisible();
  await expect.element(dialog.getByRole('alert')).not.toBeInTheDocument();
});

test("a highlight's dialog offers to open it in the reader", async () => {
  worker.use(...bookApi({ book: aBookWithTwoHighlights() }).handlers);

  const screen = await renderApp({ path: '/book/1/highlights' });
  await screen.getByText(A_HIGHLIGHT).click();

  await expect
    .element(screen.getByRole('dialog').getByRole('link', { name: 'Open in reader' }))
    .toHaveAttribute('href', '/book/1/read?highlightId=301');
});

test("a flashcard made from a highlight's dialog shows the highlight and lists under it", async () => {
  worker.use(...bookApi({ book: aBookWithTwoHighlights() }).handlers);

  const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });
  const flashcards = await openFlashcardsTab(screen);
  await userEvent.click(flashcards.getByRole('button', { name: 'New flashcard' }));

  await expect
    .element(screen.getByRole('dialog', { name: 'New flashcard' }).getByText(A_HIGHLIGHT))
    .toBeVisible();
  await saveFlashcardDialog(screen, 'New flashcard', {
    question: 'What is a map not?',
    answer: 'The territory.',
  });

  await expect
    .element(screen.getByRole('tabpanel').getByRole('button', { name: 'What is a map not?' }))
    .toBeVisible();
});

test("editing a flashcard from a highlight's dialog updates it there", async () => {
  worker.use(
    ...bookApi({
      book: aBookDetails({
        chapters: [
          aChapter({
            highlights: [
              aHighlight({
                id: 301,
                text: A_HIGHLIGHT,
                flashcards: [aFlashcard({ id: 700, highlight_id: 301, chapter_id: 10 })],
              }),
            ],
          }),
        ],
      }),
    }).handlers
  );

  const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });
  await expectQuestionEditedInTab(screen, 'What is attention?', 'What does attention do?');
});

const suggestingForTheHighlight = (questions: string[]) => {
  const api = bookApi({ book: aBookWithTwoHighlights() });
  worker.use(
    settingsWithAi(true),
    http.get('/api/v1/highlights/:highlightId/flashcard_suggestions', () =>
      HttpResponse.json({ items: questions.map((question) => ({ question, answer: 'Yes.' })) })
    ),
    ...api.handlers
  );
  return api;
};

const openHighlightSuggesting = (questions: string[]) => {
  suggestingForTheHighlight(questions);
  return renderApp({ path: '/book/1/highlights?highlightId=301' });
};

test('accepting a suggested flashcard adds it without opening the dialog', async () => {
  const screen = await openHighlightSuggesting(['What is a map not?']);
  await expectSuggestionAccepted(screen, 'What is a map not?');
  expect(screen.getByRole('dialog', { name: 'New flashcard' }).elements()).toHaveLength(0);
});

const aHighlightWithSuggestions = async (questions: string[]) => {
  const panel = await suggestFlashcards(await openHighlightSuggesting(questions));
  await expect.element(panel.getByRole('button', { name: questions[0] })).toBeVisible();
  return panel;
};

test('rejecting a suggested flashcard keeps the ones below it mounted', async () => {
  const panel = await aHighlightWithSuggestions(['Is it a map?', 'Is it a road?', 'Is it a town?']);
  const last = panel.getByRole('button', { name: 'Is it a town?' }).element();

  await userEvent.click(panel.getByRole('button', { name: 'Reject suggestion' }).first());

  await expect.element(panel.getByRole('button', { name: 'Is it a map?' })).not.toBeInTheDocument();
  await expect.element(panel.getByRole('button', { name: 'Is it a road?' })).toBeVisible();
  expect(panel.getByRole('button', { name: 'Is it a town?' }).element()).toBe(last);
});

test('the keyboard can reject one suggested flashcard after another', async () => {
  const panel = await aHighlightWithSuggestions(['Is it a map?', 'Is it a road?', 'Is it a town?']);
  const rejectButtons = panel.getByRole('button', { name: 'Reject suggestion' });
  (rejectButtons.first().element() as HTMLElement).focus();

  await userEvent.keyboard('{Enter}');
  await expect.element(rejectButtons.first()).toHaveFocus();
  await userEvent.keyboard('{Enter}');

  await expect
    .element(panel.getByRole('button', { name: 'Is it a road?' }))
    .not.toBeInTheDocument();
  await expect.element(panel.getByRole('button', { name: 'Is it a town?' })).toBeVisible();
  await expect.element(rejectButtons).toHaveFocus();
});

test('rejecting the last suggested flashcard offers new suggestions again', async () => {
  const panel = await aHighlightWithSuggestions(['Is it a map?']);

  const suggestion = panel.getByRole('button', { name: 'Is it a map?' }).element();

  await userEvent.click(panel.getByRole('button', { name: 'Reject suggestion' }));

  await expect.poll(() => suggestion.isConnected).toBe(false);
  await expect.element(panel.getByRole('button', { name: 'Suggest flashcards' })).toBeVisible();
});

test.for([
  { edit: 'an unchanged', changes: {}, origin: 'generated' },
  { edit: 'an edited', changes: { question: 'What is a map?' }, origin: 'manual' },
])(
  '$edit suggestion for a highlight is saved from the dialog as $origin',
  async ({ changes, origin }) => {
    const api = suggestingForTheHighlight(['Is it a map?']);
    const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });

    await expectSuggestionSavedFromDialog(
      screen,
      { question: 'Is it a map?', answer: 'Yes.' },
      changes
    );

    const flashcards = api.state.book.chapters
      .flatMap((chapter) => chapter.highlights)
      .flatMap((highlight) => highlight.flashcards);
    expect(flashcards).toMatchObject([
      { question: 'Is it a map?', answer: 'Yes.', ...changes, highlight_id: 301, origin },
    ]);
  }
);

test('cancelling the edit of a suggested flashcard leaves the suggestion as it was', async () => {
  const screen = await openHighlightSuggesting(['Is it a map?']);
  const panel = await suggestFlashcards(screen);
  const dialog = await openFirstSuggestion(screen, { question: 'Is it a map?', answer: 'Yes.' });
  await userEvent.fill(dialog.getByRole('textbox', { name: 'Question' }), 'What is a map?');

  await userEvent.click(dialog.getByRole('button', { name: 'Cancel' }));

  await expect.element(dialog).not.toBeInTheDocument();
  await expect.element(panel.getByRole('button', { name: 'Is it a map?' })).toBeVisible();
  await expect.element(panel.getByRole('button', { name: 'Edit suggestion' })).toHaveFocus();
});

test('a suggested flashcard that fails to save stays open and on the list', async () => {
  const screen = await openHighlightSuggesting(['Is it a map?']);
  worker.use(
    http.post('/api/v1/highlights/:highlightId/flashcards', () =>
      HttpResponse.json({ detail: 'Database is on fire' }, { status: 500 })
    )
  );
  const panel = await suggestFlashcards(screen);
  const dialog = await openFirstSuggestion(screen, { question: 'Is it a map?', answer: 'Yes.' });
  await userEvent.fill(dialog.getByRole('textbox', { name: 'Question' }), 'What is a map?');

  await userEvent.click(dialog.getByRole('button', { name: 'Save' }));

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect
    .element(dialog.getByRole('textbox', { name: 'Question' }))
    .toHaveValue('What is a map?');
  await userEvent.click(dialog.getByRole('button', { name: 'Cancel' }));
  await expect.element(panel.getByRole('button', { name: 'Is it a map?' })).toBeVisible();
});

test('the dialog cannot be dismissed while a suggested flashcard is being saved', async () => {
  const hold = aHold();
  const screen = await openHighlightSuggesting(['Is it a map?']);
  worker.use(
    http.post('/api/v1/highlights/:highlightId/flashcards', async () => {
      await hold.released;
      return HttpResponse.json({ detail: 'Database is on fire' }, { status: 500 });
    })
  );
  await suggestFlashcards(screen);
  const dialog = await openFirstSuggestion(screen, { question: 'Is it a map?', answer: 'Yes.' });
  await userEvent.click(dialog.getByRole('button', { name: 'Save' }));
  await expect.element(dialog.getByRole('button', { name: 'Saving...' })).toBeVisible();

  const backdrop = dialog.element().parentElement!;
  await userEvent.click(backdrop, { position: { x: 5, y: 5 } });
  hold.release();

  await expect.element(screen.getByRole('alert')).toBeVisible();
  await expect.element(dialog.getByRole('button', { name: 'Save' })).toBeEnabled();
});

test('the keyboard can edit and save one suggested flashcard after another', async () => {
  const screen = await openHighlightSuggesting(['Is it a map?', 'Is it a road?']);
  const panel = await suggestFlashcards(screen);
  const editButtons = panel.getByRole('button', { name: 'Edit suggestion' });
  await openFirstSuggestion(screen, { question: 'Is it a map?', answer: 'Yes.' });

  await saveFlashcardDialog(screen, 'New flashcard', {});

  await expect.poll(() => editButtons.elements()).toHaveLength(1);
  await expect.element(editButtons).toHaveFocus();
  await userEvent.keyboard('{Enter}');
  await expect
    .element(
      screen
        .getByRole('dialog', { name: 'New flashcard' })
        .getByRole('textbox', { name: 'Question' })
    )
    .toHaveValue('Is it a road?');
});

test('a book with no highlights says so, and offers nothing to search, sort or clear', async () => {
  worker.use(...bookApi({ book: aBookDetails({ chapters: [aChapter({ id: 10 })] }) }).handlers);

  const screen = await renderApp({ path: '/book/1/highlights' });

  await expect.element(screen.getByRole('main').getByRole('status')).toBeVisible();
  expect(screen.getByPlaceholder('Search highlights...').elements()).toHaveLength(0);
  expect(screen.getByRole('button', { name: /oldest|newest/ }).elements()).toHaveLength(0);
  expect(screen.getByRole('button', { name: 'Clear filters' }).elements()).toHaveLength(0);
});

const openAHighlightToTag = async (tagged: () => Response) => {
  const { handlers } = bookApi({
    book: aBookDetails({
      chapters: [aChapter({ id: 10, highlights: [aHighlight({ id: 301, text: A_HIGHLIGHT })] })],
    }),
  });
  worker.use(http.post('/api/v1/books/:bookId/highlight/:highlightId/tag', tagged), ...handlers);

  const screen = await renderApp({ path: '/book/1/highlights?highlightId=301' });
  const dialog = screen.getByRole('dialog');
  await expect.element(dialog.getByText(A_HIGHLIGHT)).toBeVisible();

  await userEvent.click(dialog.getByPlaceholder('Add tags...'));
  await userEvent.keyboard('lanterns{Enter}');
  return { screen, dialog };
};

test('a tag that landed on the highlight is marked saved', async () => {
  const { dialog } = await openAHighlightToTag(() =>
    HttpResponse.json(
      aHighlight({ id: 301, text: A_HIGHLIGHT, tags: [{ ...CLOSE_READING, name: 'lanterns' }] })
    )
  );

  await expect.element(dialog.getByText('Saved', { exact: true })).toBeVisible();
});

test('a tag that failed to save is reported and not marked saved', async () => {
  const { screen, dialog } = await openAHighlightToTag(
    () => new HttpResponse(null, { status: 500 })
  );

  await expect.element(screen.getByRole('alert')).toBeVisible();
  expect(dialog.getByText('Saved', { exact: true }).elements()).toHaveLength(0);
});
