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
import { loadCrossbillFinishedBook } from './loadCrossbillFinishedBook.ts';

const CrossbillFinishedBook = lazy(loadCrossbillFinishedBook);

/** When the book falls shut, in seconds from the start of the animation. */
const THUMP_SECONDS = 0.8;

interface BookFinishedDialogProps {
  bookId: number;
  bookTitle: string;
  onClose: () => void;
}

export const BookFinishedDialog = ({ bookId, bookTitle, onClose }: BookFinishedDialogProps) => {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const thump = useReducedMotion() ? 0 : THUMP_SECONDS;

  const reflect = () => {
    onClose();
    void navigate({ to: '/book/$bookId/reflection', params: { bookId: String(bookId) } });
  };

  return (
    <CommonDialog
      open
      onClose={onClose}
      maxWidth="sm"
      title={<CommonDialogTitle>{bookTitle}</CommonDialogTitle>}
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

          <Box sx={{ width: '100%' }}>
            <PopIn delay={thump + 0.2}>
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
