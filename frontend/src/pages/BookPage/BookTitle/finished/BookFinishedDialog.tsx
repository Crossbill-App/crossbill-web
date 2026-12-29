import type { BookDetails } from '@/api/generated/model';
import { PopIn } from '@/components/animations/PopIn.tsx';
import { CommonDialog } from '@/components/dialogs/CommonDialog.tsx';
import { CommonDialogTitle } from '@/components/dialogs/CommonDialogTitle.tsx';
import { OptionalContent } from '@/components/dialogs/OptionalContent.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { Box, Button, Stack, Typography } from '@mui/material';
import { useNavigate } from '@tanstack/react-router';
import { MotionConfig, useReducedMotion } from 'motion/react';
import { lazy, Suspense } from 'react';
import { useTranslation } from 'react-i18next';
import { BookRatingInput } from '../BookRatingInput.tsx';
import { loadCrossbillFinishedBook } from './loadCrossbillFinishedBook.ts';

const CrossbillFinishedBook = lazy(loadCrossbillFinishedBook);

/** When the book falls shut, in seconds from the start of the animation. */
const THUMP_SECONDS = 0.8;

interface BookFinishedDialogProps {
  book: BookDetails;
  onClose: () => void;
}

export const BookFinishedDialog = ({ book, onClose }: BookFinishedDialogProps) => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const thump = useReducedMotion() ? 0 : THUMP_SECONDS;

  const reflect = () => {
    onClose();
    void navigate({ to: '/book/$bookId/reflection', params: { bookId: String(book.id) } });
  };

  return (
    <CommonDialog
      open
      onClose={onClose}
      maxWidth="sm"
      title={<CommonDialogTitle>{book.title}</CommonDialogTitle>}
    >
      <MotionConfig reducedMotion="user">
        <Stack sx={{ alignItems: 'center', gap: 3, py: 3, textAlign: 'center' }}>
          <Box sx={{ width: '100%', maxWidth: 360, aspectRatio: '1200 / 960' }}>
            <OptionalContent>
              <Suspense fallback={null}>
                <CrossbillFinishedBook />
              </Suspense>
            </OptionalContent>
          </Box>

          <Box>
            <PopIn delay={thump}>
              <Typography variant="pageTitle">{t('book.finished.title')}</Typography>
            </PopIn>
            <PopIn delay={thump + 0.1}>
              <EmptyStateText>{t('book.finished.message')}</EmptyStateText>
            </PopIn>
          </Box>

          <PopIn delay={thump + 0.2}>
            {/* The stars carry the same name, so the text is not read out twice. */}
            <Typography variant="body2" aria-hidden sx={{ color: 'text.secondary' }}>
              {t('book.rating.label')}
            </Typography>
            <BookRatingInput book={book} />
          </PopIn>

          <Box sx={{ width: '100%' }}>
            <PopIn delay={thump + 0.3}>
              <Stack
                direction={{ xs: 'column', sm: 'row-reverse' }}
                sx={{ gap: 1.5, justifyContent: 'center' }}
              >
                <Button variant="contained" size="large" onClick={reflect}>
                  {t('book.finished.reflect')}
                </Button>
                <Button size="large" onClick={onClose}>
                  {t('book.finished.later')}
                </Button>
              </Stack>
            </PopIn>
          </Box>
        </Stack>
      </MotionConfig>
    </CommonDialog>
  );
};
