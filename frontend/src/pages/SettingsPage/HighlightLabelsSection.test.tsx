/**
 * Naming KOReader's colours once for every book, from Settings.
 *
 * A global label is the fallback a book shows for a colour it has not named
 * itself, so a change here has to reach the books already on screen earlier.
 */
import { aHighlightLabel, KOREADER_COLOR_CODE } from '@tests/fixtures/book';
import { renderApp } from '@tests/harness/renderApp';
import { bookApi } from '@tests/msw/bookApi';
import { globalHighlightLabelApi } from '@tests/msw/globalHighlightLabelApi';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse, type RequestHandler } from 'msw';
import { expect, test } from 'vitest';
import { page, userEvent } from 'vitest/browser';

const renderSettings = (handlers: RequestHandler[]) => {
  worker.use(...handlers);
  return renderApp({ path: '/settings' });
};

const fieldFor = (colour: string) => page.getByRole('textbox', { name: `Label for ${colour}` });

const fails = () => new HttpResponse(null, { status: 500 });

test('every KOReader colour has a field holding its global label', async () => {
  const screen = await renderSettings(globalHighlightLabelApi({ red: 'Disagree' }).handlers);

  await expect.element(fieldFor('Red')).toHaveValue('Disagree');
  await expect.element(fieldFor('Yellow')).toHaveValue('');
  expect(screen.getByRole('textbox', { name: /^Label for / }).elements()).toHaveLength(9);
});

test('naming a colour saves the trimmed name as its global label', async () => {
  const { handlers, relabels } = globalHighlightLabelApi();
  await renderSettings(handlers);

  await userEvent.fill(fieldFor('Red'), '  Disagree ');
  await userEvent.keyboard('{Enter}');

  await expect.element(page.getByText('Saved', { exact: true })).toBeVisible();
  expect(relabels).toEqual([{ url: '/api/v1/highlight-labels/red', body: { label: 'Disagree' } }]);
});

test('emptying a field deletes the global label when the field is left', async () => {
  const { handlers, relabels } = globalHighlightLabelApi({ red: 'Disagree' });
  await renderSettings(handlers);

  await userEvent.fill(fieldFor('Red'), '   ');
  await userEvent.click(fieldFor('Yellow'));

  await expect.element(page.getByText('Saved', { exact: true })).toBeVisible();
  expect(relabels).toEqual([{ url: '/api/v1/highlight-labels/red', body: null }]);
});

test('a failed save is reported and leaves the typed name in the field', async () => {
  const { handlers } = globalHighlightLabelApi({ red: 'Before' });
  await renderSettings([http.put('/api/v1/highlight-labels/:color', fails), ...handlers]);

  await userEvent.fill(fieldFor('Red'), 'Disagree');
  await userEvent.keyboard('{Enter}');

  await expect
    .element(page.getByRole('alert').filter({ hasText: 'Failed to update label' }))
    .toBeVisible();
  await expect.element(fieldFor('Red')).toHaveValue('Disagree');
});

test('labels that cannot be loaded are reported in the section', async () => {
  const screen = await renderSettings([http.get('/api/v1/highlight-labels', fails)]);

  await expect
    .element(screen.getByRole('region', { name: 'Highlight labels' }).getByRole('alert'))
    .toBeVisible();
});

test('a book already visited shows the new global label for a colour it has not named', async () => {
  const { handlers, state } = globalHighlightLabelApi();
  worker.use(
    ...handlers,
    http.get('/api/v1/books/:bookId/highlight-labels', () =>
      HttpResponse.json({
        items: [
          aHighlightLabel({
            color: 'red',
            color_code: KOREADER_COLOR_CODE.red,
            global_label: state.labels.red ?? null,
          }),
        ],
      })
    ),
    ...bookApi().handlers
  );
  const screen = await renderApp({ path: '/book/1/highlights' });
  await expect.element(screen.getByText('Red (2)').first()).toBeVisible();

  await screen.router.navigate({ to: '/settings' });
  await userEvent.fill(fieldFor('Red'), 'Disagree');
  await userEvent.keyboard('{Enter}');
  await expect.element(page.getByText('Saved', { exact: true })).toBeVisible();
  window.history.back();

  await expect.element(screen.getByText('Disagree (2)').first()).toBeVisible();
  await userEvent.click(screen.getByRole('button', { name: 'Edit labels' }).first());
  await expect
    .element(page.getByLabelText('Name for Red'))
    .toHaveAttribute('placeholder', 'Disagree');
});
