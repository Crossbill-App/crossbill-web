import { expect } from 'vitest';
import { page, userEvent } from 'vitest/browser';

/** Waits for a filtered page's empty state, then presses its one control that undoes every filter. */
export const clearFiltersFromEmptyState = async () => {
  await expect.element(page.getByRole('main').getByRole('status')).toBeVisible();
  await userEvent.click(page.getByRole('button', { name: 'Clear filters' }));
};
