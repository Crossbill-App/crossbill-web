import { aYearEndingToday, daysAgo } from '@tests/fixtures/activity';
import { renderApp } from '@tests/harness/renderApp';
import { libraryApi } from '@tests/msw/libraryApi';
import { worker } from '@tests/msw/worker';
import { expect, test } from 'vitest';

// Alone in its file: only the first grid of a page load waits for the
// calendar's lazy tooltip, which swaps every square for a new element.
test('a square swapped for its tooltip carries on blooming from the same start', async () => {
  worker.use(
    ...libraryApi(
      [],
      [],
      aYearEndingToday([{ date: daysAgo(0), pages: 30, level: 2, book_ids: [] }])
    )
  );
  const screen = await renderApp({ path: '/' });
  const square = screen.getByRole('img', { name: /^30 pages on / });
  await expect.element(square).toBeVisible();
  const before = square.element();
  const startedAt = before.getAnimations()[0].startTime;

  await expect.poll(() => square.element()).not.toBe(before);

  expect(startedAt).not.toBeNull();
  expect(Number(square.element().getAnimations()[0].startTime)).toBeCloseTo(Number(startedAt));
});
