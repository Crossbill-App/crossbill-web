import { FadeInOut } from '@/components/animations/FadeInOut.tsx';
import { Spinner } from '@/components/animations/Spinner.tsx';
import { ReviewDialog } from '@/components/features/flashcards/review/ReviewDialog.tsx';
import { PageContainer } from '@/components/layout/Layouts.tsx';
import { PageTitle } from '@/components/typography/PageTitle.tsx';
import { Box, Typography } from '@mui/material';
import { motion } from 'motion/react';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DueForReview } from './components/DueForReview.tsx';
import {
  useDueFlashcards,
  useReadingActivity,
  useRecentBooks,
  useRecentCaptures,
} from './components/landingQueries.ts';
import { ReadingActivity } from './components/ReadingActivity';
import { RecentBooks } from './components/RecentBooks';
import { RecentCaptures } from './components/RecentCaptures';

/**
 * The reader's dashboard: what they were last reading, how the year has gone,
 * which flashcards are due, and what they last marked in a book. Browsing
 * every book lives on the library page, which the app bar reaches from here as
 * from anywhere.
 *
 * Nothing renders until every section has its data, so the page fades in
 * once, whole, instead of each section popping in after its own request.
 * The spinner waits out a fast load, so it only shows when the wait is felt.
 */
export const LandingPage = () => {
  const { t } = useTranslation();
  const due = useDueFlashcards();
  const loading = [useRecentBooks(), useReadingActivity(), useRecentCaptures(), due].some(
    (query) => query.isLoading
  );
  const [reviewing, setReviewing] = useState(false);
  const dueList = due.data;
  const next = dueList?.items[0];

  return (
    <PageContainer maxWidth="xl">
      {loading ? (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.2 }}
        >
          <Spinner />
        </motion.div>
      ) : (
        <FadeInOut ekey="landing">
          <Box sx={{ mt: { xs: 6, md: 8 }, mb: 6, textAlign: 'center' }}>
            <PageTitle text={t('landing.page.title')} component="h1" />
            <Typography
              variant="body1"
              sx={{
                color: 'text.secondary',
                fontSize: '1.1rem',
              }}
            >
              {t('landing.page.subtitle')}
            </Typography>
          </Box>

          <RecentBooks />

          <ReadingActivity
            beside={
              dueList &&
              next && (
                <DueForReview
                  total={dueList.total}
                  next={next}
                  onStart={() => setReviewing(true)}
                />
              )
            }
          />

          <RecentCaptures />
        </FadeInOut>
      )}
      {/* Outside the section, which goes when a suspend in the review empties the due list. */}
      {reviewing && <ReviewDialog onClose={() => setReviewing(false)} />}
    </PageContainer>
  );
};
