/**
 * Naming the colours a book's highlights are drawn in, from the Labels section.
 *
 * A name reaches every highlight of that colour in the book, which is why it
 * lives here rather than in the dialog of one highlight.
 */
import { aHighlightLabel, KOREADER_COLOR_CODE } from '@tests/fixtures/book';
import { renderApp } from '@tests/harness/renderApp';
import { highlightLabelApi } from '@tests/msw/highlightLabelApi';
import { expect, test } from 'vitest';
import { page, userEvent } from 'vitest/browser';

/** The editor, scoped: an unnamed colour wears its own name on the sidebar chip behind the dialog too. */
const openTheLabelsEditor = async () => {
  const screen = await renderApp({ path: '/book/1/highlights' });
  await userEvent.click(screen.getByRole('button', { name: 'Edit labels' }).first());
  const dialog = page.getByRole('dialog');
  await expect.element(dialog.getByText('Highlight labels')).toBeVisible();
  return dialog;
};

const aRedLabel = (overrides: Parameters<typeof aHighlightLabel>[0] = {}) =>
  aHighlightLabel({
    color: 'red',
    color_code: KOREADER_COLOR_CODE.red,
    highlight_count: 1,
    ...overrides,
  });

test('a label row says how many highlights its name reaches', async () => {
  highlightLabelApi([aHighlightLabel({ highlight_count: 3 })]);

  const dialog = await openTheLabelsEditor();

  await expect.element(dialog.getByText('Yellow')).toBeVisible();
  await expect.element(dialog.getByText('3 highlights')).toBeVisible();
});

/** Submits a name for red in the editor, and hands back the one request that made. */
const nameRed = async (name: string) => {
  const { relabels } = highlightLabelApi([aHighlightLabel(), aRedLabel({ label: 'Before' })]);
  await openTheLabelsEditor();
  await userEvent.fill(page.getByLabelText('Name for Red'), name);
  await userEvent.keyboard('{Enter}');
  await expect.poll(() => relabels).toHaveLength(1);
  return relabels[0];
};

test("naming a colour writes the book's label for the colour it was typed under", async () => {
  const sent = await nameRed('Disagree');

  expect(sent.url).toBe('/api/v1/books/1/highlight-labels/red');
  expect(sent.body).toEqual({ label: 'Disagree' });
});

test("emptying a name clears the book's label rather than storing an empty one", async () => {
  const sent = await nameRed('');

  expect(sent.url).toBe('/api/v1/books/1/highlight-labels/red');
  expect(sent.body).toBeNull();
});

test('a colour the book has not named shows the global label it inherits', async () => {
  highlightLabelApi([aHighlightLabel(), aRedLabel({ global_label: 'Everywhere else' })]);

  await openTheLabelsEditor();

  const inheriting = page.getByLabelText('Name for Red');
  await expect.element(inheriting).toHaveAttribute('placeholder', 'Everywhere else');
  // A placeholder alone reads like any hint to type; the description is what
  // tells an inherited name from a colour with no name at all.
  await expect.element(inheriting).toHaveAccessibleDescription();
  await expect.element(page.getByLabelText('Name for Yellow')).not.toHaveAccessibleDescription();

  await userEvent.fill(inheriting, 'Mine');
  await expect.element(inheriting).not.toHaveAccessibleDescription();
});

test('a newly named colour wears its name in the sidebar', async () => {
  highlightLabelApi([aHighlightLabel({ highlight_count: 2 })]);
  const dialog = await openTheLabelsEditor();

  await userEvent.fill(page.getByLabelText('Name for Yellow'), 'Disagree');
  await userEvent.click(dialog.getByRole('button', { name: 'Done' }));

  await expect.element(page.getByRole('button', { name: 'Disagree (2)' }).first()).toBeVisible();
});

test('a colour whose name was cleared goes back to the global label it inherits', async () => {
  highlightLabelApi([aRedLabel({ label: 'Before', global_label: 'Everywhere else' })]);
  await openTheLabelsEditor();
  const name = page.getByLabelText('Name for Red');
  await expect.element(name).not.toHaveAccessibleDescription();

  await userEvent.fill(name, '');
  await userEvent.keyboard('{Enter}');

  await expect.element(name).toHaveAccessibleDescription();
  await expect.element(name).toHaveAttribute('placeholder', 'Everywhere else');
  await expect.element(name).toHaveValue('');
});

test("a colour outside KOReader's nine takes no name, and says why", async () => {
  highlightLabelApi([aHighlightLabel({ color: 'magenta', color_code: '#6B7280' })]);

  await openTheLabelsEditor();

  const name = page.getByLabelText('Name for magenta');
  await expect.element(name).toBeDisabled();
  await expect.element(name).toHaveAccessibleDescription();
});
