import type { BookActivity, BookReadingStatistics, ReadingSession } from '@/api/generated/model';

export const aReadingSession = (overrides: Partial<ReadingSession> = {}): ReadingSession => ({
  id: 200,
  book_id: 1,
  device_id: 'kindle-1',
  content_hash: 'hash',
  start_time: '2026-10-12T19:30:00Z',
  end_time: '2026-10-12T20:41:00Z',
  reading_seconds: 52 * 60 + 10,
  pages_read: 15,
  standard_page_ranges: [
    { first: 102, last: 115 },
    { first: 140, last: 140 },
  ],
  created_at: '2026-10-12T20:41:00Z',
  highlights: [],
  ...overrides,
});

/**
 * A year of reading ending on the last session, with three days coloured.
 *
 * Sparse, as the API sends it: the window is a full 365 days and only the days
 * with reading are listed.
 */
export const aBookActivity = (overrides: Partial<BookActivity> = {}): BookActivity => ({
  window_start: '2025-10-13',
  window_end: '2026-10-12',
  days: [
    { date: '2026-09-01', pages: 10, level: 1 },
    { date: '2026-09-02', pages: 30, level: 2 },
    { date: '2026-10-12', pages: 60, level: 4 },
  ],
  ...overrides,
});

export const aBookStatistics = (
  overrides: Partial<BookReadingStatistics> = {}
): BookReadingStatistics => ({
  reading_session_count: 12,
  total_reading_seconds: 8 * 3600 + 25 * 60,
  average_reading_session_seconds: 42 * 60,
  first_reading_session_start: '2026-09-01T18:00:00Z',
  last_reading_session_end: '2026-10-12T20:41:00Z',
  reading_span_days: 42,
  progress_percent: 63,
  activity: aBookActivity(),
  ...overrides,
});

/**
 * What the API sends for a book nobody has opened: a count of zero and nothing
 * to average, span or plot.
 */
export const noBookStatistics = (): BookReadingStatistics =>
  aBookStatistics({
    reading_session_count: 0,
    total_reading_seconds: 0,
    average_reading_session_seconds: null,
    first_reading_session_start: null,
    last_reading_session_end: null,
    reading_span_days: null,
    progress_percent: null,
    activity: null,
  });
