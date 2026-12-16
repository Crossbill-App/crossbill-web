import { useGetBooks } from '@/api/generated/books/books';
import { Spinner } from '@/components/animations/Spinner.tsx';
import { BookList } from '@/components/books/BookList.tsx';
import { EmptyPage } from '@/components/emptyPage/EmptyPage.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { SearchBar } from '@/components/inputs/SearchBar.tsx';
import { PageContainer } from '@/components/layout/Layouts.tsx';
import { PageHeader } from '@/components/layout/PageHeader.tsx';
import { PaginationControls } from '@/components/PaginationControls.tsx';
import { UploadEpubFab } from '@/pages/LibraryPage/UploadEpubFab.tsx';
import { Alert, Box } from '@mui/material';
import { useNavigate, useSearch } from '@tanstack/react-router';
import { useTranslation } from 'react-i18next';

const BOOKS_PER_PAGE = 32;

/**
 * Every book the reader owns, searchable and paginated.
 *
 * The query lives in the URL rather than in state: a search worth running is
 * worth linking to, and the browser's back button is then the way out of one.
 */
export const LibraryPage = () => {
  const { t } = useTranslation();
  const navigate = useNavigate({ from: '/library' });
  const { search, page } = useSearch({ from: '/library' });
  const searchText = search || '';
  const currentPage = page || 1;

  const offset = (currentPage - 1) * BOOKS_PER_PAGE;

  const { data, isLoading, isError } = useGetBooks({
    search: searchText || undefined,
    offset,
    limit: BOOKS_PER_PAGE,
  });

  const handleSearch = (value: string) => {
    navigate({
      search: (prev) => ({
        ...prev,
        search: value || undefined,
        // A narrowed result set rarely runs as deep as the page the reader was
        // on, and page 7 of two pages is an empty screen.
        page: 1,
      }),
      replace: true,
    });
  };

  const handlePageChange = (value: number) => {
    navigate({
      search: (prev) => ({
        ...prev,
        page: value,
      }),
      replace: true,
    });
  };

  const nothingYet = data?.total === 0 && !searchText;
  const totalPages = data?.total ? Math.ceil(data.total / BOOKS_PER_PAGE) : 0;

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
        count={data ? { value: data.total, unit: 'books' } : undefined}
      />

      {isLoading && <Spinner />}

      {isError && (
        <Box sx={{ py: 3 }}>
          <Alert severity="error">{t('library.libraryPage.loadFailed')}</Alert>
        </Box>
      )}

      {data?.items &&
        data.items.length === 0 &&
        (searchText ? (
          <EmptyStateText variant="page">{t('library.libraryPage.noSearchMatches')}</EmptyStateText>
        ) : (
          <EmptyPage>{t('common.emptyStates.noBooks')}</EmptyPage>
        ))}

      {data?.items && data.items.length > 0 && (
        <>
          <BookList books={data.items} pageKey={`${currentPage}-${searchText}`} />
          <PaginationControls count={totalPages} page={currentPage} onChange={handlePageChange} />
        </>
      )}

      <UploadEpubFab />
    </PageContainer>
  );
};
