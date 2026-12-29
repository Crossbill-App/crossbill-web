import type { BooksWithDueFlashcards } from '@/api/generated/model';
import { FadeInOut } from '@/components/animations/FadeInOut.tsx';
import { leavingProps } from '@/components/animations/leavingProps.ts';
import { Spinner } from '@/components/animations/Spinner.tsx';
import { ReviewDialog } from '@/components/features/flashcards/review/ReviewDialog.tsx';
import { APP_BAR_HEIGHT, PageContainer } from '@/components/layout/Layouts.tsx';
import { motion, MotionConfig } from 'motion/react';
import { useState } from 'react';
import { DashboardRow } from './components/DashboardRow.tsx';
import { DueForReview } from './components/DueForReview.tsx';
import { DueForReviewError } from './components/DueForReviewError.tsx';
import {
  useBooksWithDueFlashcards,
  useReadingActivity,
  useRecentBooks,
  useRecentCaptures,
} from './components/landingQueries.ts';
import { ReadingActivity } from './components/ReadingActivity';
import { RecentBooks } from './components/RecentBooks';
import { RecentCaptures } from './components/RecentCaptures';

/** Room under the app bar for a focused control's outline. */
const FOCUS_AIR = '8px';

/**
 * On every element, as the activity grid scrolls to days that never take the focus.
 * Scroll padding on the root would also scroll the page for controls in the bar.
 */
const CLEAR_OF_APP_BAR = {
  '& *': {
    scrollMarginTop: {
      xs: `calc(${APP_BAR_HEIGHT.xs} + ${FOCUS_AIR})`,
      sm: `calc(${APP_BAR_HEIGHT.sm} + ${FOCUS_AIR})`,
    },
  },
};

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
  const due = useBooksWithDueFlashcards();
  // Not `isLoading`, which a failed query turns true again on every retry.
  const loading = [useRecentBooks(), useReadingActivity(), useRecentCaptures(), due].some(
    (query) => !query.isFetched
  );
  const [entered, setEntered] = useState(false);
  const [reviewing, setReviewing] = useState(false);
  const anyDue = due.data !== undefined && due.data.total > 0;
  // Keeps the last due flashcards on the page until their section has faded out.
  const [shownDue, setShownDue] = useState<BooksWithDueFlashcards | null>(null);
  if (!loading && anyDue && due.data !== shownDue) setShownDue(due.data);
  const dueFailed = !loading && due.data === undefined;
  const roomForDue = shownDue !== null || dueFailed;

  return (
    <PageContainer maxWidth="xl" sx={CLEAR_OF_APP_BAR}>
      {loading ? (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          transition={{ delay: 0.3, duration: 0.2 }}
        >
          <Spinner />
        </motion.div>
      ) : (
        <FadeInOut ekey="landing" onEntered={() => setEntered(true)}>
          <RecentBooks />

          <MotionConfig transition={{ duration: 0.3, ease: 'easeInOut' }}>
            <DashboardRow
              main={
                <motion.div layout="position" layoutDependency={roomForDue}>
                  <ReadingActivity compact={roomForDue} entered={entered} />
                </motion.div>
              }
              aside={
                shownDue ? (
                  <motion.div
                    {...leavingProps(!anyDue)}
                    initial={false}
                    animate={{ opacity: anyDue ? 1 : 0 }}
                    transition={{ duration: 0.2 }}
                    onAnimationComplete={() => {
                      if (!anyDue) setShownDue(null);
                    }}
                  >
                    <DueForReview due={shownDue} onStart={() => setReviewing(true)} />
                  </motion.div>
                ) : (
                  dueFailed && (
                    <DueForReviewError
                      onRetry={() => void due.refetch()}
                      retrying={due.isFetching}
                    />
                  )
                )
              }
            />

            <motion.div layout="position" layoutDependency={roomForDue}>
              <RecentCaptures />
            </motion.div>
          </MotionConfig>
        </FadeInOut>
      )}
      {/* Outside the section, which goes when a suspend in the review empties the due list. */}
      {reviewing && (
        <ReviewDialog openedFrom={{ page: 'landing_page' }} onClose={() => setReviewing(false)} />
      )}
    </PageContainer>
  );
};
