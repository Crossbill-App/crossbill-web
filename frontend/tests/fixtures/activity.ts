import type { LibraryActivity, LibraryStatistics } from '@/api/generated/model';
import { DateTime } from 'luxon';

/**
 * A library's activity grid, empty unless a test fills it in. The window is a
 * year ending on the last day anything was read, as the backend's is.
 */
export const aReadingActivity = (overrides: Partial<LibraryActivity> = {}): LibraryActivity => ({
  window_start: '2025-09-01',
  window_end: '2026-09-01',
  days: [],
  books: [],
  ...overrides,
});

/** A day `ago` days back on the browser's clock, the one the grid's days are counted on. */
export const daysAgo = (ago: number) => DateTime.now().minus({ days: ago }).toISODate();

/** A library's activity grid over the year ending today, read on `days`. */
export const aYearEndingToday = (days: LibraryActivity['days']): LibraryActivity =>
  aReadingActivity({ window_start: daysAgo(364), window_end: daysAgo(0), days });

/**
 * The numbers beside a library's grid. A quiet reader by default: nothing read
 * today, so a test that cares about a figure names the one it cares about.
 */
export const aReadingSummary = (overrides: Partial<LibraryStatistics> = {}): LibraryStatistics => ({
  last_read: '2026-09-01',
  reading_seconds_today: 0,
  total_reading_seconds: 0,
  streak_days: 0,
  days_read: 0,
  books_read: 0,
  ...overrides,
});
