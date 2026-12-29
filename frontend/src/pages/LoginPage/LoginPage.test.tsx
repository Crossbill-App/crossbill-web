import { renderApp } from '@tests/harness/renderApp';
import { settingsWithUserRegistrations } from '@tests/msw/auth';
import { worker } from '@tests/msw/worker';
import { http, HttpResponse } from 'msw';
import { expect, test } from 'vitest';

test('the login and registration pages link to each other', async () => {
  worker.use(
    http.post('/api/v1/auth/refresh', () => new HttpResponse(null, { status: 401 })),
    settingsWithUserRegistrations(true)
  );
  const screen = await renderApp({ path: '/login' });

  await screen.getByRole('link', { name: 'Create one' }).click();
  await expect.element(screen.getByLabelText('Confirm password')).toBeVisible();

  await screen.getByRole('link', { name: 'Sign in' }).click();
  await expect.element(screen.getByRole('link', { name: 'Create one' })).toBeVisible();
});
