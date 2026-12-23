import type { BookSort, SortOrder } from '@/api/generated/model';
import { LibraryPage } from '@/pages/LibraryPage/LibraryPage';
import {
  isBookSort,
  isSortOrder,
  isStageFilter,
  type StageFilterValue,
} from '@/pages/LibraryPage/listControls/libraryListOptions.ts';
import { createFileRoute } from '@tanstack/react-router';

export type LibrarySearch = {
  search?: string;
  page?: number;
  stages?: StageFilterValue[];
  sort?: BookSort;
  order?: SortOrder;
};

export const Route = createFileRoute('/library')({
  component: LibraryPage,
  validateSearch: (search: Record<string, unknown>): LibrarySearch => {
    return {
      search: (search.search as string | undefined) || undefined,
      page: Number(search.page) || 1,
      stages: Array.isArray(search.stages) ? search.stages.filter(isStageFilter) : undefined,
      sort: isBookSort(search.sort) ? search.sort : undefined,
      order: isSortOrder(search.order) ? search.order : undefined,
    };
  },
});
