import type { BookDetails } from '@/api/generated/model';
import { BookCover } from '@/components/BookCover.tsx';
import { IconButtonWithTooltip } from '@/components/buttons/IconButtonWithTooltip.tsx';
import { ReadingStageChip } from '@/pages/BookPage/Reflection/ReadingStageChip.tsx';
import { ManageIcon } from '@/theme/Icons.tsx';
import { Box, Divider, LinearProgress, Tooltip, Typography } from '@mui/material';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { BookDescription } from './BookDescription.tsx';
import { BookEditDialog } from './BookEditDialog.tsx';
import { BookRatingInput } from './BookRatingInput.tsx';
import { BookStatisticsStrip } from './BookStatisticsStrip.tsx';
import { BookFinishedDialog } from './finished/BookFinishedDialog.tsx';
import { loadCrossbillFinishedBook } from './finished/loadCrossbillFinishedBook.ts';

export interface BookTitleProps {
  book: BookDetails;
}

const titleActionSx = {
  color: 'text.primary',
  ml: 0.5,
  verticalAlign: 'middle',
  '& svg': { fontSize: '1.75rem' },
} as const;

export const BookTitle = ({ book }: BookTitleProps) => {
  const { t } = useTranslation();
  const [editDialogOpen, setEditDialogOpen] = useState(false);
  const [celebrating, setCelebrating] = useState(false);

  const handleEdit = () => {
    setEditDialogOpen(true);
  };

  const progress = book.progress_percent ?? 0;

  return (
    <>
      {celebrating && <BookFinishedDialog book={book} onClose={() => setCelebrating(false)} />}
      <Box
        sx={{
          display: 'grid',
          gridTemplateColumns: { xs: '1fr', lg: '280px 1fr 280px' },
          gap: 4,
          mb: 2.5,
        }}
      >
        {/* Book Cover */}
        <Box
          sx={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            alignSelf: 'start',
            width: '100%',
          }}
        >
          <Box
            sx={{
              flexShrink: 0,
              width: { xs: 160, sm: 200 },
              height: { xs: 240, sm: 280 },
            }}
          >
            <BookCover
              coverFile={book.cover_file ?? null}
              title={book.title}
              blurhash={book.cover_blurhash}
              height="100%"
              width="100%"
              sx={{
                boxShadow: 3,
                borderRadius: 1,
                transition: 'box-shadow 0.3s ease, transform 0.3s ease',
              }}
            />
          </Box>
          <Tooltip title={t('book.title.progress', { progress })} arrow>
            <LinearProgress
              variant="determinate"
              value={progress}
              sx={{ width: { xs: 160, md: 200 }, mt: 2, borderRadius: 1, height: 6 }}
            />
          </Tooltip>
          <Box sx={{ display: 'flex', mt: 1.5 }}>
            <BookRatingInput book={book} />
          </Box>
          <ReadingStageChip
            bookId={book.id}
            readingStage={book.reading_stage ?? null}
            // The dialog retries the load itself, so a failure here is moot.
            onMenuOpen={() => void loadCrossbillFinishedBook().catch(() => undefined)}
            onFinished={() => setCelebrating(true)}
          />
        </Box>

        {/* Book Info */}
        <Box
          sx={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'flex-start',
            justifyContent: 'space-between',
            textAlign: 'left',
            width: { xs: '100%', lg: 'auto' },
            position: 'relative',
          }}
        >
          <Box sx={{ mb: 2 }}>
            <Typography variant="h1" component="h1" aria-label={book.title} sx={{ mb: 0 }}>
              {book.title}
              <IconButtonWithTooltip
                label={t('book.shared.manageBook')}
                onClick={handleEdit}
                icon={<ManageIcon />}
                size="small"
                sx={titleActionSx}
              />
            </Typography>

            <Typography
              variant="h2"
              sx={{
                color: 'primary.main',
                mb: { xs: 2, md: 2 },
                width: '100%',
              }}
              gutterBottom
            >
              {book.authors || t('common.fallbacks.unknownAuthor')}
            </Typography>

            <BookDescription description={book.description ?? null} />
          </Box>

          <Box sx={{ width: '100%' }}>
            <Divider sx={{ width: '100%', mb: 1 }} />
            <BookStatisticsStrip book={book} />
          </Box>
        </Box>
      </Box>

      {/* Edit dialog */}
      <BookEditDialog book={book} open={editDialogOpen} onClose={() => setEditDialogOpen(false)} />
    </>
  );
};
