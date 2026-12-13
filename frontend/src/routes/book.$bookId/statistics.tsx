import { ReadingStatisticsPage } from '@/pages/BookPage/ReadingStatistics/ReadingStatisticsPage';
import { createFileRoute } from '@tanstack/react-router';

type StatisticsSearch = {
  readingSessionPage?: number;
};

export const Route = createFileRoute('/book/$bookId/statistics')({
  component: ReadingStatisticsPage,
  validateSearch: (search: Record<string, unknown>): StatisticsSearch => ({
    readingSessionPage: search.readingSessionPage ? Number(search.readingSessionPage) : undefined,
  }),
});
