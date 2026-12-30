import { aBookDetails } from '@tests/fixtures/book';
import { aBookActivity, aBookStatistics, aReadingSession } from '@tests/fixtures/sessions';
import { renderApp } from '@tests/harness/renderApp';
import { bookApi } from '@tests/msw/bookApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

/**
 * The statistics tab, over an API serving `state`.
 *
 * `alsoHandle` goes in through a `use` call of its own, after the happy path.
 * Within a single call MSW gives the earlier argument precedence, so passing
 * both together would let `bookApi`'s handler shadow the override rather than
 * the other way round.
 */
const renderStatisticsTab = async (
  state: Parameters<typeof bookApi>[0] = {},
  ...alsoHandle: Parameters<typeof worker.use>
) => {
  const { handlers } = bookApi({ book: aBookDetails(), ...state });
  worker.use(...handlers);
  if (alsoHandle.length > 0) {
    worker.use(...alsoHandle);
  }

  return renderApp({ path: '/book/1/statistics' });
};

const statisticsFails = http.get(
  '/api/v1/books/:bookId/statistics',
  () => new HttpResponse(null, { status: 500 })
);

const oneSession = { sessions: [aReadingSession({ id: 200 })] };

test('a session card headlines the session and lists its pages and reading time', async () => {
  const screen = await renderStatisticsTab(oneSession);

  // The headline's date and time are rendered in the browser's own locale, so
  // only its shape is asserted here; the two facts below are locale-free.
  await expect.element(screen.getByRole('heading', { name: /^Session / })).toBeVisible();
  await expect
    .element(screen.getByText('15 pages read · 102 – 115, 140', { exact: true }))
    .toBeVisible();
  // The reading time, not the 1h 11m from the session's start to its end.
  await expect.element(screen.getByText('Reading time 52m')).toBeVisible();
});

test('a session that read no page long enough says it read none', async () => {
  const screen = await renderStatisticsTab({
    sessions: [aReadingSession({ id: 200, pages_read: 0, standard_page_ranges: [] })],
  });

  await expect.element(screen.getByText('0 pages read', { exact: true })).toBeVisible();
  await expect.element(screen.getByText('Reading time 52m')).toBeVisible();
});

test('the sessions tab reports having no sessions', async () => {
  const screen = await renderStatisticsTab({ sessions: [] });

  await expect.element(screen.getByRole('main').getByRole('status')).toBeVisible();
  expect(screen.getByRole('heading', { name: /^Session / }).elements()).toHaveLength(0);
});

test('the tab pages five sessions at a time', async () => {
  const screen = await renderStatisticsTab({
    sessions: Array.from({ length: 5 }, (_, index) => aReadingSession({ id: 200 + index })),
    sessionTotal: 7,
  });

  await expect.element(screen.getByRole('heading', { name: /^Session / }).first()).toBeVisible();
  expect(screen.getByRole('heading', { name: /^Session / }).elements()).toHaveLength(5);

  // 7 sessions over a page of 5: a second page, and no third.
  await expect.element(screen.getByRole('button', { name: 'Go to page 2' })).toBeVisible();
  expect(screen.getByRole('button', { name: 'Go to page 3' }).elements()).toHaveLength(0);
});

test('the tab summarises the reading above the list', async () => {
  const screen = await renderStatisticsTab({ ...oneSession, statistics: aBookStatistics() });

  await expect.element(screen.getByText('63%')).toBeVisible();
  await expect
    .element(screen.getByRole('progressbar', { name: 'Reading progress' }))
    .toHaveAttribute('aria-valuenow', '63');
  await expect.element(screen.getByText('8h 25m')).toBeVisible();
  await expect.element(screen.getByText('42m')).toBeVisible();
  await expect.element(screen.getByText('42 days')).toBeVisible();
  // The book's statistics strip above the tabs says "Last read <date>" too, so this
  // one is matched exactly rather than by substring.
  await expect.element(screen.getByText('Last read', { exact: true })).toBeVisible();
});

test('a book nobody has opened summarises itself at zero', async () => {
  const screen = await renderStatisticsTab({ sessions: [] });

  await expect.element(screen.getByRole('main').getByRole('status')).toBeVisible();
  // Zeroes rather than a missing summary: a section that disappears reads as
  // a page that failed to load.
  await expect.element(screen.getByText('Time read')).toBeVisible();
  await expect.element(screen.getByText('0m')).toBeVisible();
  await expect.element(screen.getByText('Sessions').first()).toBeVisible();
  await expect
    .element(screen.getByRole('progressbar', { name: 'Reading progress' }))
    .toHaveAttribute('aria-valuenow', '0');
  // Nothing was measured, so nothing is claimed about what a session is like.
  expect(screen.getByText('Average session').elements()).toHaveLength(0);
  expect(screen.getByText('Reading span').elements()).toHaveLength(0);
});

test('a book with no recorded position summarises the sessions without a progress bar', async () => {
  const screen = await renderStatisticsTab({
    ...oneSession,
    statistics: aBookStatistics({ progress_percent: null }),
  });

  await expect.element(screen.getByText('8h 25m')).toBeVisible();
  expect(screen.getByRole('progressbar', { name: 'Reading progress' }).elements()).toHaveLength(0);
});

test('a failed statistics summary reports itself and leaves the sessions listed', async () => {
  const screen = await renderStatisticsTab(oneSession, statisticsFails);

  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'Failed to load reading statistics.' }))
    .toBeVisible();
  await expect
    .element(screen.getByText('15 pages read · 102 – 115, 140', { exact: true }))
    .toBeVisible();
  expect(screen.getByText('Time read').elements()).toHaveLength(0);
});

test('the activity grid draws the whole window, not only the days that were read', async () => {
  const screen = await renderStatisticsTab({ ...oneSession, statistics: aBookStatistics() });

  await expect.element(screen.getByRole('option', { name: / on / }).first()).toBeVisible();

  // The API sends three days and the window's two ends; every day between them
  // is the client's to fill, so a 365-day window must draw 365 squares.
  expect(screen.getByRole('option', { name: / on / }).elements()).toHaveLength(365);
});

test('every square says what its day came to, tooltip or not', async () => {
  const screen = await renderStatisticsTab({ ...oneSession, statistics: aBookStatistics() });

  // The dates are rendered in the browser's own locale, so each label is
  // matched by the count that opens it. A phone cannot hover a tooltip, so
  // this label is the only way to the number there.
  await expect.element(screen.getByRole('option', { name: /^60 pages on / })).toBeVisible();
  await expect.element(screen.getByRole('option', { name: /^10 pages on / })).toBeVisible();
  // A day nobody read is a square all the same, and says so.
  expect(screen.getByRole('option', { name: /^Nothing read on / }).elements()).toHaveLength(362);
});

/** The grid's last days, each told apart by its page count. */
const LAST_DAY = { date: '2026-10-12', pages: 60, level: 4 };
const DAY_BEFORE = { date: '2026-10-11', pages: 50, level: 3 };
const WEEK_BEFORE = { date: '2026-10-05', pages: 40, level: 2 };
const FIRST_DAY = { date: '2025-10-13', pages: 20, level: 1 };

const renderGridOfFourDays = async () => {
  // The pointer stays where an earlier test left it, which can be on something with a tooltip.
  await userEvent.hover(document.body, { position: { x: 0, y: 0 } });
  const days = [FIRST_DAY, WEEK_BEFORE, DAY_BEFORE, LAST_DAY];
  const statistics = aBookStatistics({ activity: aBookActivity({ days }) });
  const screen = await renderStatisticsTab({ ...oneSession, statistics });
  const grid = screen.getByRole('listbox', { name: /^Reading activity/ });
  await expect.element(grid).toBeVisible();
  return { screen, grid };
};

const tooltipOf = (screen: Awaited<ReturnType<typeof renderApp>>, { pages }: { pages: number }) =>
  screen.getByRole('tooltip').filter({ hasText: new RegExp(`^${pages} pages on `) });

const MOST_TAB_STOPS = 40;

const tabInto = async (element: Element) => {
  for (let stops = 0; stops < MOST_TAB_STOPS && document.activeElement !== element; stops++) {
    await userEvent.tab();
  }
  expect(document.activeElement).toBe(element);
};

test('the grid is announced as one summary of the window', async () => {
  const { grid } = await renderGridOfFourDays();

  await expect.element(grid).toHaveAccessibleName(/read on 4 days$/);
});

test('a grid with nothing read is summed up as such', async () => {
  const screen = await renderStatisticsTab({ sessions: [] });

  await expect.element(screen.getByRole('listbox', { name: /nothing read yet$/ })).toBeVisible();
});

test('the keyboard enters the grid on its last day and leaves it with one more tab', async () => {
  const { screen, grid } = await renderGridOfFourDays();
  await expect.element(screen.getByRole('tooltip')).not.toBeInTheDocument();

  await tabInto(grid.element());
  await expect.element(tooltipOf(screen, LAST_DAY)).toBeVisible();

  await userEvent.tab();
  expect(document.activeElement?.closest('[role="listbox"]')).toBeNull();
  await expect.element(screen.getByRole('tooltip')).not.toBeInTheDocument();
});

test('the arrow keys move between days and weeks, showing what each day came to', async () => {
  const { screen, grid } = await renderGridOfFourDays();
  await tabInto(grid.element());

  const moves = [
    ['{ArrowUp}', DAY_BEFORE],
    ['{ArrowDown}', LAST_DAY],
    ['{ArrowLeft}', WEEK_BEFORE],
    ['{ArrowRight}', LAST_DAY],
    ['{ArrowRight}', LAST_DAY],
    ['{Home}', FIRST_DAY],
    ['{ArrowUp}', FIRST_DAY],
    ['{End}', LAST_DAY],
  ] as const;
  for (const [key, day] of moves) {
    await userEvent.keyboard(key);
    await expect.element(tooltipOf(screen, day)).toBeVisible();
    const active = document.getElementById(grid.element().getAttribute('aria-activedescendant')!);
    await expect.element(active).toHaveAccessibleName(new RegExp(`^${day.pages} pages on `));
  }
});

test('escape puts the tooltip away until the next move', async () => {
  const { screen, grid } = await renderGridOfFourDays();
  await tabInto(grid.element());
  await expect.element(screen.getByRole('tooltip')).toBeVisible();

  await userEvent.keyboard('{Escape}');
  await expect.element(screen.getByRole('tooltip')).not.toBeInTheDocument();

  await userEvent.keyboard('{ArrowUp}');
  await expect.element(tooltipOf(screen, DAY_BEFORE)).toBeVisible();
});

test("a book's grid shows its days without blooming them in", async () => {
  const screen = await renderStatisticsTab({ ...oneSession, statistics: aBookStatistics() });

  const read = screen.getByRole('option', { name: /^60 pages on / });
  await expect.element(read).toBeVisible();
  expect(read.element().getAnimations()).toHaveLength(0);
});

test('a day read under half a page says so rather than nothing read', async () => {
  const activity = aBookActivity({
    days: [
      { date: '2026-09-01', pages: 0, level: 1 },
      { date: '2026-10-12', pages: 60, level: 2 },
    ],
  });
  const screen = await renderStatisticsTab({
    ...oneSession,
    statistics: aBookStatistics({ activity }),
  });

  await expect
    .element(screen.getByRole('option', { name: /^Under half a page on / }))
    .toBeVisible();
  expect(screen.getByRole('option', { name: /^Nothing read on / }).elements()).toHaveLength(363);
});

test('the grid says what its squares count and what darker means', async () => {
  const screen = await renderStatisticsTab({ ...oneSession, statistics: aBookStatistics() });

  // The window's months are rendered in the browser's own locale, so only the
  // count that follows them is asserted here.
  await expect.element(screen.getByText(/· pages read$/)).toBeVisible();
  await expect.element(screen.getByText('Less')).toBeVisible();
  await expect.element(screen.getByText('More')).toBeVisible();
});

test('a book with nothing to plot draws the year empty', async () => {
  const screen = await renderStatisticsTab({ sessions: [] });

  await expect
    .element(screen.getByRole('option', { name: /^Nothing read on / }).first())
    .toBeVisible();
  expect(screen.getByRole('option', { name: /^Nothing read on / }).elements()).toHaveLength(365);
  // Nothing was read, so there is no scale from less to more to explain.
  await expect.element(screen.getByText(/· nothing read yet$/)).toBeVisible();
  expect(screen.getByText('Less').elements()).toHaveLength(0);
});

test('a failed statistics request leaves the grid off the page entirely', async () => {
  const screen = await renderStatisticsTab(oneSession, statisticsFails);

  // The snackbar reports the failure once; a grid claiming an empty year
  // would be a second, and a false, account of the same thing.
  await expect
    .element(screen.getByRole('alert').filter({ hasText: 'Failed to load reading statistics.' }))
    .toBeVisible();
  expect(screen.getByRole('option', { name: / on / }).elements()).toHaveLength(0);
  expect(screen.getByRole('option', { name: /^Nothing read on / }).elements()).toHaveLength(0);
});
