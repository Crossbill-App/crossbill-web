import { getContrastRatio } from '@mui/material/styles';
import { aBookCard, aBookDetails } from '@tests/fixtures/book';
import { renderApp } from '@tests/harness/renderApp';
import { atCompactViewport } from '@tests/harness/viewport';
import { bookApi } from '@tests/msw/bookApi';
import { libraryApi } from '@tests/msw/libraryApi';
import { worker } from '@tests/msw/worker';
import { expect, test } from 'vitest';
import { type Locator, page, userEvent } from 'vitest/browser';

const BOOK_TITLE = 'The Pragmatic Reader';

/**
 * A book page, with the library primed behind it. The book page's own rails
 * are its tab nav, so it is the page that proves global navigation has a home
 * of its own rather than borrowing one.
 *
 * Waits for the book to be on screen: every assertion below is about what the
 * chrome around a loaded page offers, and one made mid-load would pass on an
 * empty page.
 */
const aBookPage = async () => {
  const { handlers } = bookApi({ book: aBookDetails({ title: BOOK_TITLE }) });
  worker.use(...handlers, ...libraryApi([aBookCard({ title: BOOK_TITLE })]));

  const screen = await renderApp({ path: '/book/1' });
  await expect.element(screen.getByRole('heading', { name: BOOK_TITLE })).toBeVisible();

  return screen;
};

/** The dashboard, loaded, with the library primed behind it. */
const aDashboard = async () => {
  worker.use(...libraryApi([aBookCard({ title: BOOK_TITLE })]));

  const screen = await renderApp({ path: '/' });
  await expect.element(screen.getByRole('heading', { name: 'Recent books' })).toBeVisible();

  return screen;
};

/** Focuses `control` and asserts its outline has WCAG's 3:1 against the bar, menu or drawer behind it. */
const expectVisibleFocusOutline = async (control: Locator) => {
  const element = control.element() as HTMLElement;
  const surface = element.closest('.MuiPaper-root');
  if (!surface) throw new Error('The control is on no Paper surface');

  // A script's focus shows an outline only while the latest input was a key press.
  await userEvent.keyboard('{Shift}');
  element.focus();
  const { outlineStyle, outlineColor } = getComputedStyle(element);
  expect(outlineStyle).not.toBe('none');
  expect(
    getContrastRatio(outlineColor, getComputedStyle(surface).backgroundColor)
  ).toBeGreaterThanOrEqual(3);
};

test('the library is one click away from a book', async () => {
  const screen = await aBookPage();

  await userEvent.click(screen.getByRole('link', { name: 'Library', exact: true }));

  await expect.element(screen.getByRole('heading', { name: 'Library', exact: true })).toBeVisible();
  expect(window.location.pathname).toBe('/library');
});

test('the bar marks which destination you are on', async () => {
  worker.use(...libraryApi([aBookCard()]));

  const screen = await renderApp({ path: '/library' });

  await expect.element(screen.getByRole('navigation', { name: 'Global navigation' })).toBeVisible();
  await expect
    .element(screen.getByRole('link', { name: 'Library', exact: true }))
    .toHaveAttribute('data-status', 'active');
  await expect
    .element(screen.getByRole('link', { name: 'Home', exact: true }))
    .not.toHaveAttribute('data-status', 'active');
});

test('the bar treats a book as part of the library', async () => {
  const screen = await aBookPage();

  await expect
    .element(screen.getByRole('link', { name: 'Library', exact: true }))
    .toHaveAttribute('data-status', 'active');
  await expect
    .element(screen.getByRole('link', { name: 'Home', exact: true }))
    .not.toHaveAttribute('data-status', 'active');
});

test('below md the destinations move into the drawer', async () => {
  await atCompactViewport(async () => {
    const screen = await aDashboard();

    // Hidden by `display: none`, so the role query does not reach it at all.
    await expect
      .element(screen.getByRole('link', { name: 'Library', exact: true }))
      .not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }));
    await expect
      .element(screen.getByRole('navigation', { name: 'Global navigation' }))
      .toBeVisible();
    await userEvent.click(screen.getByRole('link', { name: 'Library', exact: true }));

    await expect.element(screen.getByText(BOOK_TITLE)).toBeVisible();
    expect(window.location.pathname).toBe('/library');
  });
});

test('the drawer carries the account entries the account icon hides on a phone', async () => {
  await atCompactViewport(async () => {
    const screen = await aDashboard();

    await expect.element(screen.getByRole('button', { name: 'Account' })).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }));

    await expect.element(screen.getByRole('link', { name: 'Settings' })).toBeVisible();
    await expect.element(screen.getByRole('button', { name: 'Log out' })).toBeVisible();
  });
});

test('widening past md closes the phone drawer', async () => {
  await atCompactViewport(async () => {
    const screen = await aDashboard();

    await userEvent.click(screen.getByRole('button', { name: 'Open navigation' }));
    await expect.element(screen.getByRole('link', { name: 'Settings' })).toBeVisible();

    await page.viewport(1440, 900);

    await expect.element(screen.getByRole('link', { name: 'Settings' })).not.toBeInTheDocument();
  });
});

test('a phone leaves a book without opening the drawer', async () => {
  await atCompactViewport(async () => {
    const screen = await aBookPage();

    await userEvent.click(screen.getByRole('link', { name: 'Library', exact: true }));

    await expect
      .element(screen.getByRole('heading', { name: 'Library', exact: true }))
      .toBeVisible();
    expect(window.location.pathname).toBe('/library');
  });
});

test('keyboard focus is visible on the bar and in its account menu', async () => {
  const screen = await aDashboard();

  await expectVisibleFocusOutline(screen.getByRole('link', { name: 'Home', exact: true }));
  await expectVisibleFocusOutline(screen.getByRole('link', { name: 'Library', exact: true }));
  await expectVisibleFocusOutline(screen.getByRole('button', { name: 'Account' }));

  await userEvent.keyboard('{Enter}');
  const settings = screen.getByRole('menuitem', { name: 'Settings' });
  await expect.element(settings).toBeVisible();
  await expectVisibleFocusOutline(settings);
});

test('keyboard focus is visible on the phone bar and in its drawer', async () => {
  await atCompactViewport(async () => {
    const screen = await aDashboard();

    await expectVisibleFocusOutline(screen.getByRole('button', { name: 'Search' }));
    await expectVisibleFocusOutline(screen.getByRole('button', { name: 'Open navigation' }));

    await userEvent.keyboard('{Enter}');
    const home = screen.getByRole('link', { name: 'Home', exact: true });
    await expect.element(home).toBeVisible();
    await expectVisibleFocusOutline(home);
  });
});
