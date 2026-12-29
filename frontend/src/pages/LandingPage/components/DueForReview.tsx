import type { BooksWithDueFlashcards, BookWithDueFlashcards } from '@/api/generated/model';
import { BookCover } from '@/components/BookCover.tsx';
import { Box, Button, Typography } from '@mui/material';
import { useTranslation } from 'react-i18next';
import { DashboardSection } from './DashboardSection.tsx';

/** Books shown by their covers. */
const SHOWN_BOOKS = 3;

/** The narrowest section that fits the larger covers beside a readable line of text. */
const ROOMY_SECTION = 460;

/** How far each cover moves per place in the stack while the button is hovered. */
const SPREAD_PX = 6;

const COVER = {
  small: { '--cover-width': '104px', '--cover-height': '152px', '--cover-step': '20px' },
  large: { '--cover-width': '120px', '--cover-height': '176px', '--cover-step': '36px' },
};

const CoverStack = ({ books }: { books: BookWithDueFlashcards[] }) => (
  <Box
    sx={{
      position: 'relative',
      flexShrink: 0,
      width: `calc(var(--cover-width) + ${books.length - 1} * var(--cover-step))`,
      height: 'var(--cover-height)',
    }}
  >
    {books.map((book, place) => (
      <Box
        key={book.id}
        className="due-cover"
        sx={{
          '--place': place,
          position: 'absolute',
          top: 0,
          left: 'calc(var(--place) * var(--cover-step))',
          zIndex: books.length - place,
          width: 'var(--cover-width)',
          height: 'var(--cover-height)',
          transition: 'transform 0.3s ease',
        }}
      >
        <BookCover
          coverFile={book.cover_file}
          title={book.title}
          blurhash={book.cover_blurhash}
          height="100%"
          sx={{ boxShadow: 3, borderRadius: 1 }}
        />
      </Box>
    ))}
  </Box>
);

interface DueForReviewProps {
  due: BooksWithDueFlashcards;
  onStart: () => void;
}

/** The books with due flashcards, how many are due in all, and the button that starts the Review. */
export const DueForReview = ({ due, onStart }: DueForReviewProps) => {
  const { t } = useTranslation();

  return (
    <DashboardSection title={t('landing.waitingForYou.title')}>
      <Box sx={{ containerType: 'inline-size' }}>
        <Box
          sx={{
            ...COVER.small,
            display: 'flex',
            alignItems: 'flex-start',
            gap: 2.5,
            [`@container (min-width: ${ROOMY_SECTION}px)`]: { ...COVER.large, gap: 4 },
            '@media (hover: hover)': {
              '&:has(button:hover) .due-cover': {
                transform: `translateX(calc(var(--place) * ${SPREAD_PX}px))`,
              },
            },
          }}
        >
          <CoverStack books={due.books.slice(0, SHOWN_BOOKS)} />
          <Box sx={{ flex: 1, minWidth: 0 }}>
            <Typography sx={{ fontSize: '1.1rem', lineHeight: 1.5, mb: 2 }}>
              {t('landing.dueForReview.count', { count: due.total })}
            </Typography>
            <Button variant="contained" onClick={onStart}>
              {t('landing.dueForReview.start')}
            </Button>
          </Box>
        </Box>
      </Box>
    </DashboardSection>
  );
};
