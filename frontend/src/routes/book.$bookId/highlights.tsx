import { HighlightsPage } from '@/pages/BookPage/Highlights/HighlightsPage';
import { parseDateSearchParam } from '@/pages/BookPage/common/highlightDates.ts';
import { createFileRoute } from '@tanstack/react-router';

type HighlightsSearch = {
  queryText?: string;
  tagId?: number;
  labelColor?: string;
  highlightId?: number;
  from?: string;
  to?: string;
};

export const Route = createFileRoute('/book/$bookId/highlights')({
  component: HighlightsPage,
  validateSearch: (search: Record<string, unknown>): HighlightsSearch => ({
    queryText: (search.queryText as string | undefined) || undefined,
    tagId: (search.tagId as number | undefined) || undefined,
    labelColor: (search.labelColor as string | undefined) || undefined,
    highlightId: (search.highlightId as number | undefined) || undefined,
    from: parseDateSearchParam(search.from),
    to: parseDateSearchParam(search.to),
  }),
});
