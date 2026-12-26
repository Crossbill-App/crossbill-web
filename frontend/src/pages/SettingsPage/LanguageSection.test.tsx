import { i18n } from '@/i18n';
import { initialLanguage } from '@/i18n/languages.ts';
import { renderApp } from '@tests/harness/renderApp';
import { settingsWithEmbeddings } from '@tests/msw/auth';
import { worker } from '@tests/msw/worker';
import { afterEach, expect, test } from 'vitest';
import { userEvent } from 'vitest/browser';

afterEach(async () => {
  await i18n.changeLanguage('en');
});

test('choosing a language translates the app and is remembered', async () => {
  worker.use(settingsWithEmbeddings(false));
  const screen = await renderApp({ path: '/settings' });

  await userEvent.click(screen.getByRole('combobox', { name: 'Language' }));
  await userEvent.click(screen.getByRole('option', { name: '繁體中文' }));

  await expect.element(screen.getByRole('heading', { name: '設定', level: 1 })).toBeVisible();
  await expect.element(screen.getByRole('combobox', { name: '語言' })).toBeVisible();
  expect(document.documentElement.lang).toBe('zh-TW');
  expect(initialLanguage()).toBe('zh-TW');
});
