/// <reference types="@vitest/browser-playwright" />
import type { LibraryActivity } from '@/api/generated/model';
import { lastSeenKey } from '@/pages/LandingPage/components/useUnseenReadingDays.ts';
import { aYearEndingToday, daysAgo } from '@tests/fixtures/activity';
import { aUser } from '@tests/fixtures/auth';
import { aBookCard } from '@tests/fixtures/book';
import { renderApp } from '@tests/harness/renderApp';
import { afterTheAnswersRender } from '@tests/harness/settle';
import { atCompactViewport } from '@tests/harness/viewport';
import { libraryApi } from '@tests/msw/libraryApi';
import { worker } from '@tests/msw/worker';
import { afterEach, expect, test } from 'vitest';
import { cdp } from 'vitest/browser';

type Screen = Awaited<ReturnType<typeof renderApp>>;

/** One day read `ago` days back, told apart from the others by its page count. */
const aDayRead = (ago: number, pages: number) => ({
  date: daysAgo(ago),
  pages,
  level: 2,
  book_ids: [],
});

const A_MONTH_AGO = aDayRead(30, 10);
const THREE_DAYS_AGO = aDayRead(3, 20);
const TODAY = aDayRead(0, 30);
const EVERY_DAY = [A_MONTH_AGO, THREE_DAYS_AGO, TODAY];
const RECENT_DAYS = [THREE_DAYS_AGO, TODAY];

const squareOf = (screen: Screen, pages: number) =>
  screen.getByRole('img', { name: new RegExp(`^${pages} pages on `) });

const visitTheDashboard = async (days: LibraryActivity['days']) => {
  worker.use(...libraryApi([], [aBookCard({ title: 'Emma' })], aYearEndingToday(days)));
  const screen = await renderApp({ path: '/' });
  await expect.element(squareOf(screen, days[0].pages)).toBeVisible();
  return screen;
};

const rememberedDay = () => window.localStorage.getItem(lastSeenKey(aUser().id));

/** The grid has been on screen, so its days are remembered as seen. */
const untilTheGridIsSeen = () => expect.poll(rememberedDay).toBe(daysAgo(0));

const bloomOf = (screen: Screen, pages: number) =>
  squareOf(screen, pages).element().getAnimations()[0];

const leaveTheDashboard = (screen: Screen) => screen.router.navigate({ to: '/library' });

const returnToTheDashboard = async (screen: Screen) => {
  await screen.router.navigate({ to: '/' });
  await expect.element(squareOf(screen, TODAY.pages)).toBeVisible();
};

const lastSaw = (date: string) => window.localStorage.setItem(lastSeenKey(aUser().id), date);

const pagesOf = (days: LibraryActivity['days']) => days.map((day) => day.pages);

/** The page counts of the `days` whose squares bloom, oldest first. */
const bloomingPages = (screen: Screen, days: LibraryActivity['days']) =>
  pagesOf(days).filter((pages) => squareOf(screen, pages).element().getAnimations().length > 0);

const askForLessMotion = () =>
  cdp().send('Emulation.setEmulatedMedia', {
    features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
  });

const stopAskingForLessMotion = () => cdp().send('Emulation.setEmulatedMedia', { features: [] });

afterEach(stopAskingForLessMotion);

test('the days read since the grid was last seen bloom in', async () => {
  lastSaw(daysAgo(5));

  const screen = await visitTheDashboard(EVERY_DAY);

  expect(bloomingPages(screen, EVERY_DAY)).toEqual(pagesOf(RECENT_DAYS));
});

test('a device that never showed the grid blooms in every day read', async () => {
  const screen = await visitTheDashboard(EVERY_DAY);

  expect(bloomingPages(screen, EVERY_DAY)).toEqual(pagesOf(EVERY_DAY));
});

test('a last-seen day that is not a date counts as never seen', async () => {
  lastSaw('last tuesday');

  const screen = await visitTheDashboard(EVERY_DAY);

  expect(bloomingPages(screen, EVERY_DAY)).toEqual(pagesOf(EVERY_DAY));
});

test('a day read since the grid was seen earlier today does not bloom again', async () => {
  lastSaw(daysAgo(0));

  const screen = await visitTheDashboard(EVERY_DAY);

  expect(bloomingPages(screen, EVERY_DAY)).toEqual([]);
});

test('coming back to the dashboard the same day blooms nothing', async () => {
  const screen = await visitTheDashboard(RECENT_DAYS);
  await untilTheGridIsSeen();

  await leaveTheDashboard(screen);
  await returnToTheDashboard(screen);

  expect(bloomingPages(screen, RECENT_DAYS)).toEqual([]);
});

test('another user on the same device sees their own days bloom', async () => {
  window.localStorage.setItem(lastSeenKey(aUser().id + 1), daysAgo(0));

  const screen = await visitTheDashboard(RECENT_DAYS);

  expect(bloomingPages(screen, RECENT_DAYS)).toEqual(pagesOf(RECENT_DAYS));
});

test('the bloom sweeps from the oldest day to the newest', async () => {
  const screen = await visitTheDashboard(EVERY_DAY);

  const startOf = (pages: number) => bloomOf(screen, pages).effect?.getTiming().delay ?? -1;
  expect(startOf(THREE_DAYS_AGO.pages)).toBeGreaterThan(startOf(A_MONTH_AGO.pages));
  expect(startOf(TODAY.pages)).toBeGreaterThan(startOf(THREE_DAYS_AGO.pages));
});

test('a grid below the fold waits for the reader to scroll to it', async () => {
  await atCompactViewport(
    async () => {
      const screen = await visitTheDashboard(RECENT_DAYS);
      const heading = screen.getByRole('heading', { name: 'Emma' }).element();
      await expect.poll(() => heading.checkVisibility({ opacityProperty: true })).toBe(true);
      await afterTheAnswersRender(screen.queryClient);
      expect(bloomOf(screen, TODAY.pages).playState).toBe('paused');
      expect(rememberedDay()).toBeNull();

      squareOf(screen, TODAY.pages).element().scrollIntoView({ block: 'center' });

      await expect.poll(() => bloomOf(screen, TODAY.pages).playState).toBe('running');
      await untilTheGridIsSeen();
    },
    { height: 400 }
  );
});

// The calendar does this to every square once its lazy tooltip has loaded.
test('a square replaced while it blooms carries on from the same start', async () => {
  const screen = await visitTheDashboard(RECENT_DAYS);
  await expect.poll(() => bloomOf(screen, TODAY.pages).playState).toBe('running');
  const square = squareOf(screen, TODAY.pages).element();
  const startedAt = Number(bloomOf(screen, TODAY.pages).startTime);

  const replacement = square.cloneNode() as Element;
  square.replaceWith(replacement);

  await expect.poll(() => Number(replacement.getAnimations()[0].startTime)).toBeCloseTo(startedAt);
  replacement.replaceWith(square);
});

test('a reader who asks for less motion sees the days without the bloom', async () => {
  await askForLessMotion();

  const screen = await visitTheDashboard(RECENT_DAYS);

  expect(bloomingPages(screen, RECENT_DAYS)).toEqual([]);
});

test('a reader who asks for less motion has the days remembered as seen', async () => {
  await askForLessMotion();
  const screen = await visitTheDashboard(RECENT_DAYS);
  await untilTheGridIsSeen();
  await stopAskingForLessMotion();

  await leaveTheDashboard(screen);
  await returnToTheDashboard(screen);

  expect(bloomingPages(screen, RECENT_DAYS)).toEqual([]);
});
