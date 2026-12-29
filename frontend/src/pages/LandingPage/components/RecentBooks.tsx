import { BOOK_CARD_WIDTH, BOOK_COVER_HEIGHT, BookCard } from '@/components/books/BookCard.tsx';
import { Carousel } from '@/components/carousel/Carousel.tsx';
import { CarouselItem } from '@/components/carousel/CarouselItem.tsx';
import { EmptyPage } from '@/components/emptyPage/EmptyPage.tsx';
import { PAGE_GUTTER } from '@/components/layout/Layouts.tsx';
import { Alert, Box, Link } from '@mui/material';
import { createLink } from '@tanstack/react-router';
import { Trans, useTranslation } from 'react-i18next';
import { DashboardSection } from './DashboardSection.tsx';
import { RECENT_BOOKS_LIMIT, useRecentBooks } from './landingQueries.ts';

const RouterLink = createLink(Link);

/**
 * Matches the all-books grid from sm up; tighter on phones, where a 32px gap
 * would cost the row its second cover.
 */
const CAROUSEL_GAP = { xs: 2, sm: 4 };

/** `CAROUSEL_GAP.sm` in pixels, at MUI's 8px spacing unit. */
const CAROUSEL_GAP_PX = CAROUSEL_GAP.sm * 8;

/**
 * How wide the row of covers runs once every cover of it is on screen. The
 * activity band below is capped at the same width so the two rows end together.
 */
export const RECENT_ROW_WIDTH =
  RECENT_BOOKS_LIMIT * BOOK_CARD_WIDTH + (RECENT_BOOKS_LIMIT - 1) * CAROUSEL_GAP_PX;

/**
 * The landing page's row of covers for books the user last opened, or last
 * synced from an e-reader. One row rather than two: the same handful of books
 * tends to be both, and showing them twice said nothing extra.
 *
 * A reader with no books keeps the section and is told what fills it, rather
 * than meeting a dashboard with a heading missing from it.
 */
export const RecentBooks = () => {
  const { t } = useTranslation();
  const { data, isError, isSuccess } = useRecentBooks();
  const books = data?.items;
  const empty = isSuccess && !books?.length;

  return (
    <DashboardSection title={t('landing.recentBooks.title')}>
      {isError && (
        <Box sx={{ py: 3 }}>
          <Alert severity="error">{t('landing.recentBooks.loadError')}</Alert>
        </Box>
      )}

      {empty && (
        <EmptyPage>
          <Trans
            i18nKey="landing.recentBooks.empty"
            components={{ libraryLink: <RouterLink to="/library" /> }}
          />
        </EmptyPage>
      )}

      {books && books.length > 0 && (
        <Carousel
          aria-label={t('landing.recentBooks.title')}
          gap={CAROUSEL_GAP}
          bleed={PAGE_GUTTER}
          controlsHeight={BOOK_COVER_HEIGHT}
        >
          {books.map((book) => (
            <CarouselItem key={book.id}>
              <BookCard book={book} animateOnMount={false} />
            </CarouselItem>
          ))}
        </Carousel>
      )}
    </DashboardSection>
  );
};
