import { useGetBooks } from '@/api/generated/books/books';
import type { BookSort, SortOrder } from '@/api/generated/model';
import { Spinner } from '@/components/animations/Spinner.tsx';
import { BookList } from '@/components/books/BookList.tsx';
import { EmptyPage } from '@/components/emptyPage/EmptyPage.tsx';
import { FilteredEmptyState } from '@/components/FilteredEmptyState.tsx';
import { SearchBar } from '@/components/inputs/SearchBar.tsx';
import { PageContainer } from '@/components/layout/Layouts.tsx';
import { PageHeader } from '@/components/layout/PageHeader.tsx';
import { PaginationControls } from '@/components/PaginationControls.tsx';
import { FilterAndSortDrawer } from '@/pages/LibraryPage/listControls/FilterAndSortDrawer.tsx';
import {
  DEFAULT_SORT,
  naturalOrder,
  toggleStage,
  type StageFilterValue,
} from '@/pages/LibraryPage/listControls/libraryListOptions.ts';
import { SortMenu } from '@/pages/LibraryPage/listControls/SortMenu.tsx';
import { StageFilter } from '@/pages/LibraryPage/listControls/StageFilter.tsx';
import { UploadEpubFab } from '@/pages/LibraryPage/UploadEpubFab.tsx';
import type { LibrarySearch } from '@/routes/library';
import { Alert, Box, useMediaQuery, type Theme } from '@mui/material';
import { Navigate, useNavigate, useSearch } from '@tanstack/react-router';
import { useTranslation } from 'react-i18next';

const BOOKS_PER_PAGE = 32;

/**
 * Every book the reader owns: searchable, filterable by reading stage, sortable
 * and paginated.
 *
 * The query lives in the URL rather than in state: a search worth running is
 * worth linking to, and the browser's back button is then the way out of one.
 */
export const LibraryPage = () => {
  const { t } = useTranslation();
  const isPhone = useMediaQuery((theme: Theme) => theme.breakpoints.down('sm'));
  const navigate = useNavigate({ from: '/library' });
  const {
    search,
    page,
    stages = [],
    sort = DEFAULT_SORT,
    order = naturalOrder(sort),
  } = useSearch({ from: '/library' });
  const searchText = search || '';
  const currentPage = page || 1;

  const offset = (currentPage - 1) * BOOKS_PER_PAGE;

  const { data, isLoading, isError, isPlaceholderData } = useGetBooks(
    {
      search: searchText || undefined,
      reading_stage: stages.length > 0 ? stages : undefined,
      sort,
      order,
      offset,
      limit: BOOKS_PER_PAGE,
    },
    {
      query: {
        // Keep the books on screen while a filter or sort loads. Not across
        // pages, where the spinner is what brings the reader back to the top,
        // and not an empty list, which would claim the new query found nothing.
        placeholderData: (previous) =>
          previous?.offset === offset && previous.total > 0 ? previous : undefined,
      },
    }
  );

  const updateList = (
    changes: Partial<LibrarySearch> | ((prev: LibrarySearch) => Partial<LibrarySearch>)
  ) => {
    navigate({
      search: (prev) => ({
        ...prev,
        ...(typeof changes === 'function' ? changes(prev) : changes),
        // A narrowed or reordered result set makes the page the reader was on
        // meaningless, and page 7 of two pages is an empty screen.
        page: 1,
      }),
      replace: true,
    });
  };

  const handleSearch = (value: string) => updateList({ search: value || undefined });

  // From the URL, not from `stages`: a second quick tap can land before the
  // first one has rendered, and must not undo it.
  const handleStageToggle = (stage: StageFilterValue) =>
    updateList((prev) => {
      const next = toggleStage(prev.stages ?? [], stage);
      return { stages: next.length > 0 ? next : undefined };
    });

  const handleSortChange = (next: BookSort) => {
    if (next === sort) return;
    updateList({ sort: next === DEFAULT_SORT ? undefined : next, order: undefined });
  };

  const handleOrderChange = (next: SortOrder) =>
    updateList({ order: next === naturalOrder(sort) ? undefined : next });

  const clearFilters = () => updateList({ search: undefined, stages: undefined });

  const handlePageChange = (value: number) => {
    navigate({
      search: (prev) => ({
        ...prev,
        page: value,
      }),
      replace: true,
    });
  };

  const isFiltered = Boolean(searchText) || stages.length > 0;
  const nothingYet = data?.total === 0 && !isFiltered;
  const totalPages = data?.total ? Math.ceil(data.total / BOOKS_PER_PAGE) : 0;

  const stageProps = { stages, onStageToggle: handleStageToggle };
  const sortProps = {
    sort,
    order,
    onSortChange: handleSortChange,
    onOrderChange: handleOrderChange,
  };

  return (
    <PageContainer maxWidth="xl">
      <PageHeader
        title={t('common.nav.library')}
        search={
          !nothingYet && (
            <SearchBar
              onSearch={handleSearch}
              placeholder={t('library.libraryPage.searchPlaceholder')}
              initialValue={searchText}
            />
          )
        }
        sort={
          !nothingYet &&
          (isPhone ? (
            <FilterAndSortDrawer {...stageProps} {...sortProps} />
          ) : (
            <SortMenu {...sortProps} />
          ))
        }
        filters={!nothingYet && !isPhone && <StageFilter {...stageProps} />}
        count={data ? { value: data.total, unit: 'books' } : undefined}
      />

      {isLoading && <Spinner />}

      {isError && (
        <Box sx={{ py: 3 }}>
          <Alert severity="error">{t('library.libraryPage.loadFailed')}</Alert>
        </Box>
      )}

      {/* A page past the end, left behind when the list shrank. */}
      {data && data.items.length === 0 && data.total > 0 && (
        <Navigate to="/library" search={(prev) => ({ ...prev, page: totalPages })} replace />
      )}

      {data?.total === 0 &&
        (isFiltered ? (
          <FilteredEmptyState
            message={
              stages.length > 0
                ? t('library.libraryPage.noFilterMatches')
                : t('library.libraryPage.noSearchMatches')
            }
            onClearFilters={clearFilters}
          />
        ) : (
          <EmptyPage>{t('common.emptyStates.noBooks')}</EmptyPage>
        ))}

      {data?.items && data.items.length > 0 && (
        <>
          <Box sx={{ opacity: isPlaceholderData ? 0.5 : 1, transition: 'opacity 0.2s ease' }}>
            <BookList books={data.items} pageKey={String(currentPage)} />
          </Box>
          <PaginationControls count={totalPages} page={currentPage} onChange={handlePageChange} />
        </>
      )}

      <UploadEpubFab />
    </PageContainer>
  );
};
