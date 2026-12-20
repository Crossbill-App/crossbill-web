import { renderApp } from '@tests/harness/renderApp';
import { analyticsApi } from '@tests/msw/analyticsApi';
import { settingsWithAnalytics } from '@tests/msw/auth';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse, type RequestHandler } from 'msw';
import { expect, test } from 'vitest';
import { page, userEvent } from 'vitest/browser';

const GRANTED_AT = '2026-12-01T10:00:00Z';

const renderSettings = (handlers: RequestHandler[]) => {
  worker.use(settingsWithAnalytics(true), ...handlers);
  return renderApp({ path: '/settings' });
};

const analyticsSwitch = () => page.getByRole('switch', { name: /analytics/i });

const withdrawConfirmation = () => page.getByRole('alertdialog');

test('the analytics switch is hidden while analytics is off for the instance', async () => {
  worker.use(settingsWithAnalytics(false));

  const screen = await renderApp({ path: '/settings' });
  await expect.element(screen.getByRole('heading', { name: 'Settings' })).toBeVisible();

  expect(analyticsSwitch().elements()).toHaveLength(0);
});

test('a User who never granted consent sees the switch off', async () => {
  await renderSettings(analyticsApi().handlers);

  await expect.element(analyticsSwitch()).toBeEnabled();
  await expect.element(analyticsSwitch()).not.toBeChecked();
});

test('switching analytics on grants consent', async () => {
  const api = analyticsApi();
  await renderSettings(api.handlers);

  await userEvent.click(analyticsSwitch());

  await expect.element(analyticsSwitch()).toBeChecked();
  expect(api.state.consent.granted_at).not.toBeNull();
});

test('switching analytics off asks first, and on confirm withdraws consent', async () => {
  const api = analyticsApi({ granted_at: GRANTED_AT });
  await renderSettings(api.handlers);
  await expect.element(analyticsSwitch()).toBeChecked();

  await userEvent.click(analyticsSwitch());
  await expect.element(withdrawConfirmation()).toBeVisible();
  expect(api.state.consent.granted_at).toBe(GRANTED_AT);

  await userEvent.click(withdrawConfirmation().getByRole('button', { name: 'Switch off' }));

  await expect.element(analyticsSwitch()).not.toBeChecked();
  await expect.element(withdrawConfirmation()).not.toBeInTheDocument();
  expect(api.state.consent.granted_at).toBeNull();
});

test('cancelling the confirmation keeps consent granted', async () => {
  const api = analyticsApi({ granted_at: GRANTED_AT });
  await renderSettings(api.handlers);

  await userEvent.click(analyticsSwitch());
  await userEvent.click(withdrawConfirmation().getByRole('button', { name: 'Cancel' }));

  await expect.element(analyticsSwitch()).toBeChecked();
  expect(api.state.consent.granted_at).toBe(GRANTED_AT);
});

test('a failed grant reports the error and leaves the switch off', async () => {
  await renderSettings([
    http.put('/api/v1/analytics/consent', () => new HttpResponse(null, { status: 500 })),
    ...analyticsApi().handlers,
  ]);

  await userEvent.click(analyticsSwitch());

  await expect
    .element(page.getByRole('alert').filter({ hasText: 'Failed to switch analytics on' }))
    .toBeVisible();
  await expect.element(analyticsSwitch()).not.toBeChecked();
});

test('a failed withdrawal reports the error and leaves the switch on', async () => {
  const api = analyticsApi({ granted_at: GRANTED_AT });
  await renderSettings([
    http.delete('/api/v1/analytics/consent', () => new HttpResponse(null, { status: 500 })),
    ...api.handlers,
  ]);

  await userEvent.click(analyticsSwitch());
  await userEvent.click(withdrawConfirmation().getByRole('button', { name: 'Switch off' }));

  await expect
    .element(page.getByRole('alert').filter({ hasText: 'Failed to switch analytics off' }))
    .toBeVisible();
  await expect.element(withdrawConfirmation()).not.toBeInTheDocument();
  await expect.element(analyticsSwitch()).toBeChecked();
  expect(api.state.consent.granted_at).toBe(GRANTED_AT);
});

test('a failed load reports the error and leaves the switch disabled', async () => {
  await renderSettings([
    http.get('/api/v1/analytics/consent', () => new HttpResponse(null, { status: 500 })),
  ]);

  await expect
    .element(page.getByRole('alert').filter({ hasText: 'Failed to load whether analytics is on' }))
    .toBeVisible();
  await expect.element(analyticsSwitch()).toBeDisabled();
});
