import { ReaderPage } from '@/pages/ReaderPage/ReaderPage.tsx';
import { createFileRoute } from '@tanstack/react-router';

type ReaderSearch = {
  highlightId?: number;
  chapterId?: number;
  /** A Cited Range, read only where both of its ends are given. */
  startXpoint?: string;
  endXpoint?: string;
};

const xpointIn = (value: unknown) => (typeof value === 'string' && value ? value : undefined);

// `book_` keeps this a sibling of `/book/$bookId` rather than a child, so the
// reader gets the whole viewport instead of the book page's layout.
export const Route = createFileRoute('/book_/$bookId/read')({
  component: ReaderPage,
  validateSearch: (search: Record<string, unknown>): ReaderSearch => ({
    highlightId: (search.highlightId as number | undefined) || undefined,
    chapterId: (search.chapterId as number | undefined) || undefined,
    startXpoint: xpointIn(search.startXpoint),
    endXpoint: xpointIn(search.endXpoint),
  }),
});
