import type { FlashcardReviewRequestRating } from '@/api/generated/model';
import { OptionalContent } from '@/components/dialogs/OptionalContent.tsx';
import { EmptyStateText } from '@/components/EmptyStateText.tsx';
import { Eyebrow } from '@/components/typography/Eyebrow.tsx';
import { tabularNums } from '@/theme/theme.ts';
import { Box, Typography } from '@mui/material';
import { countBy } from 'lodash';
import { motion, MotionConfig, useReducedMotion } from 'motion/react';
import { lazy, Suspense, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { DoneButton } from './DoneButton.tsx';
import { loadCrossbillPinecone } from './loadCrossbillPinecone.ts';
import { RATINGS } from './useReviewKeys.ts';

const CrossbillPinecone = lazy(loadCrossbillPinecone);

/** When the pine cone bursts open, in seconds from the start of the animation. */
const BURST_SECONDS = 0.7;

const PopIn = ({ delay, children }: { delay: number; children: ReactNode }) => (
  <motion.div
    initial={{ opacity: 0, y: 16, scale: 0.85 }}
    animate={{ opacity: 1, y: 0, scale: 1 }}
    transition={{
      type: 'spring',
      stiffness: 380,
      damping: 18,
      delay,
      opacity: { duration: 0.2, delay },
    }}
  >
    {children}
  </motion.div>
);

interface ReviewFinishedProps {
  ratings: readonly FlashcardReviewRequestRating[];
  onDone: () => void;
}

export const ReviewFinished = ({ ratings, onDone }: ReviewFinishedProps) => {
  const { t } = useTranslation();
  const counts = countBy(ratings);
  const burst = useReducedMotion() ? 0 : BURST_SECONDS;

  return (
    <MotionConfig reducedMotion="user">
      <Box
        sx={{
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          gap: 3,
          textAlign: 'center',
        }}
      >
        <Box sx={{ width: '100%', maxWidth: 320, aspectRatio: '1200 / 960' }}>
          <OptionalContent>
            <Suspense fallback={null}>
              <CrossbillPinecone />
            </Suspense>
          </OptionalContent>
        </Box>

        <Box>
          <PopIn delay={burst}>
            <Typography variant="pageTitle">{t('review.finished.title')}</Typography>
          </PopIn>
          <PopIn delay={burst + 0.1}>
            <EmptyStateText>{t('review.finished.message')}</EmptyStateText>
          </PopIn>
        </Box>

        <Box
          component="ul"
          aria-label={t('review.finished.ratings')}
          sx={{
            display: 'grid',
            gridTemplateColumns: 'repeat(4, 1fr)',
            listStyle: 'none',
            m: 0,
            p: 0,
            width: '100%',
            maxWidth: 360,
          }}
        >
          {RATINGS.map(({ rating }, index) => (
            <li key={rating}>
              <PopIn delay={burst + 0.2 + index * 0.05}>
                <Typography
                  variant="h1"
                  component="div"
                  sx={{ color: 'primary.main', ...tabularNums }}
                >
                  {counts[rating] ?? 0}
                </Typography>
                <Eyebrow>{t(`review.ratings.${rating}`)}</Eyebrow>
              </PopIn>
            </li>
          ))}
        </Box>

        <Box sx={{ width: '100%', mt: 1 }}>
          <PopIn delay={burst + 0.3}>
            <DoneButton onClick={onDone} />
          </PopIn>
        </Box>
      </Box>
    </MotionConfig>
  );
};
